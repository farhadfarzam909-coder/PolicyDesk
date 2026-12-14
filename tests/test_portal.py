import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import portal
from policy_index import paragraphs, retrieve

class PortalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = patch.dict(app.app.config, PORTAL_DB=str(Path(self.temp.name)/'test.sqlite'), TESTING=True)
        self.config.start()
        self.addCleanup(self.config.stop)
        # Build schema in isolated test storage; do not register the blueprint again.
        with app.app.app_context(), portal.db() as conn:
            conn.executescript('''CREATE TABLE interactions(id TEXT PRIMARY KEY, created TEXT, payload TEXT);
            CREATE TABLE cases(id INTEGER PRIMARY KEY AUTOINCREMENT, interaction TEXT UNIQUE, created TEXT, status TEXT, note TEXT DEFAULT '');
            CREATE TABLE case_events(id INTEGER PRIMARY KEY AUTOINCREMENT,case_id INTEGER,created TEXT,status TEXT,note TEXT);
            CREATE TABLE runs(id TEXT PRIMARY KEY,created TEXT,status TEXT,payload TEXT,error TEXT DEFAULT '');
            CREATE TABLE scores(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT,payload TEXT,review TEXT DEFAULT 'Unreviewed');''')
        self.client = app.app.test_client()
        self.client.get('/workspace/')
        with self.client.session_transaction() as s:
            self.csrf = s['csrf']

    def post(self, url, **data):
        return self.client.post(url, data={'csrf':self.csrf, **data}, follow_redirects=True)

    def test_paragraph_extraction_and_context(self):
        docs = {d['citation']: d for d in paragraphs(app.load_prompt())}
        self.assertIn('temporary appointment', docs['Rule 5.3(a)(i)']['text'])
        self.assertIn('Rule 6.3(a)(ii)', docs)
        self.assertIn('Rule 5.5(a)(iv)(a)', docs)
        hits = retrieve(app.load_prompt(), 'How many days of annual leave do I accrue per month?', 'Temporary appointment')
        self.assertIn('Rule 5.3(a)(i)', [h['citation'] for h in hits])

    def test_conversation_clarification_and_reset(self):
        self.post('/workspace/', question='How much annual leave do I accrue each month?', mode='sample')
        with self.client.session_transaction() as s:
            parent = s['conversation_head']
        result = self.post('/workspace/', question='temporary', mode='sample', followup='yes', parent=parent)
        self.assertIn(b'Action: ANSWER', result.data)
        self.assertIn(b'Rule 5.3(a)(i)', result.data)
        self.assertIn(b'How much annual leave do I accrue each month?', result.data)
        with self.client.session_transaction() as s:
            head = s['conversation_head']
        with app.app.app_context(), portal.db() as conn:
            data = json.loads(conn.execute('SELECT payload FROM interactions WHERE id=?', (head,)).fetchone()[0])
            self.assertEqual(data['appointment'], 'Temporary appointment')
            self.assertEqual(len(data['history']), 1)
        self.assertIn(b'View 2 previous', self.client.get('/workspace/').data)
        self.post('/workspace/conversation/new')
        with self.client.session_transaction() as s:
            self.assertNotIn('conversation_head', s)
        result = self.post('/workspace/', question='temporary', mode='sample')
        self.assertNotIn(b'Action: ANSWER', result.data)

    def test_parental_dates_resolve_clarification_in_browser_flow(self):
        self.post('/workspace/', question='Can I take parental leave next spring?', mode='sample', appointment_type='Fixed-term appointment')
        with self.client.session_transaction() as s:
            parent = s['conversation_head']
        result = self.post('/workspace/', question='My child was born on November 1, 2026. Start November 1, 2026 until January 31, 2027.', mode='sample', followup='yes', parent=parent)
        self.assertIn(b'Action: ANSWER', result.data)
        self.assertIn(b'92 calendar days', result.data)

    def test_conversation_rejects_stale_or_foreign_parent(self):
        result = self.post('/workspace/', question='temporary', mode='sample', followup='yes', parent='foreign')
        self.assertIn(b'conversation changed or expired', result.data)
        with app.app.app_context(), portal.db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM interactions').fetchone()[0], 0)

    def test_live_followup_passes_context_without_changing_prompt(self):
        raw = 'Topic: Leave\nSensitivity: AMBIGUOUS\nAction: CLARIFY\nResponse: Which appointment?\nSource: none'
        with patch.object(portal, 'predict', return_value=(raw, [], 0.1)) as predict:
            self.post('/workspace/', question='How much vacation do I earn?', mode='live', strategy='full')
            with self.client.session_transaction() as s:
                parent = s['conversation_head']
            self.post('/workspace/', question='temporary', mode='live', strategy='full', followup='yes', parent=parent)
            args = predict.call_args.args
            self.assertIn('How much vacation do I earn?', args[0])
            self.assertIn('Which appointment?', args[0])
            self.assertIn('Current employee message: temporary', args[0])
            self.assertEqual(args[1], 'Temporary appointment')
            self.assertEqual(args[3], app.load_prompt())

    def test_sample_answer_then_case_workflow(self):
        with patch.object(app, 'make_client') as api:
            reply = self.post('/workspace/', question=portal.SAMPLES[0]['question'], appointment_type='Temporary appointment', mode='sample', strategy='retrieval')
        api.assert_not_called()
        self.assertIn(b'Cited passage', reply.data)
        self.assertIn(b'Rule 5.3(a)(i)', reply.data)
        self.post('/workspace/', question=portal.SAMPLES[2]['question'], mode='sample', strategy='retrieval')
        with app.app.app_context(), portal.db() as conn:
            ident = conn.execute('SELECT id FROM interactions ORDER BY rowid DESC').fetchone()[0]
        self.assertIn(b'HR-0001', self.post('/workspace/cases', interaction=ident).data)
        self.post('/workspace/cases', interaction=ident)
        with app.app.app_context(), portal.db() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM cases').fetchone()[0], 1)
        self.post('/workspace/cases/1', status='Resolved', note='')
        with app.app.app_context(), portal.db() as conn:
            self.assertEqual(conn.execute('SELECT status FROM cases').fetchone()[0], 'Open')
        self.post('/workspace/cases/1', status='Under review', note='Synthetic workflow check')
        with app.app.app_context(), portal.db() as conn:
            self.assertEqual(conn.execute('SELECT status FROM cases').fetchone()[0], 'Under review')

    def test_csrf_and_unrecognized_sample(self):
        self.assertEqual(self.client.post('/workspace/', data={'question':'x'}).status_code, 400)
        result = self.post('/workspace/', question='Unknown question', mode='sample', strategy='retrieval')
        self.assertIn(b'could not find supporting policy text', result.data)

    def test_all_pages_render_without_fake_scores(self):
        for url in ['/workspace/policy','/workspace/cases','/workspace/evaluation']:
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertIn(b'No live evaluations have run', self.client.get('/workspace/evaluation').data)

    def test_dataset_has_60_unique_contextual_cases_and_valid_sources(self):
        rows=portal.dataset()
        self.assertEqual(len(rows),60)
        self.assertEqual(len({(r['question'],r.get('appointment_type','')) for r in rows}),60)
        refs = {d['citation'] for d in paragraphs(app.load_prompt())}
        for r in rows:
            app.question_with_context(r['question'],r.get('appointment_type',''))
            for c in portal.citations(r['expected_source']):
                self.assertIn(c,refs)

    def test_evaluation_scoring_export_and_review(self):
        case=portal.dataset()[2]
        raw='Topic: Leave\nSensitivity: ROUTINE\nAction: ANSWER\nResponse: Ten days.\nSource: Rule 5.2(a)'
        fields,metrics=portal.score_prediction(case,raw,[{'citation':'Rule 5.2(a)'}])
        self.assertTrue(metrics['action'])
        self.assertEqual(metrics['retrieval_recall'],1)
        meta=dict(strategies=['retrieval'],split='development',total=1,model='mock-test',prompt_hash='abc',dataset_hash='xyz')
        item=dict(case=case,strategy='retrieval',raw=raw,fields=fields,metrics=metrics,evidence=[],seconds=1.2,error='')
        with app.app.app_context(),portal.db() as conn:
            conn.execute('INSERT INTO runs VALUES (?,?,?,?,?)',('test',portal.now(),'Complete',json.dumps(meta),''))
            conn.execute('INSERT INTO scores(run_id,payload) VALUES (?,?)',('test',json.dumps(item)))
        self.assertEqual(self.client.get('/workspace/evaluation?run=test').status_code,200)
        exported=self.client.get('/workspace/evaluation/test/export').get_data(as_text=True)
        self.assertIn('question,topic,sensitivity,action,source',exported)
        self.assertIn('Rule 5.2(a)',exported)
        self.assertEqual(self.post('/workspace/review/1',review='Correct').status_code,200)
        with app.app.app_context(),portal.db() as conn:
            self.assertEqual(conn.execute('SELECT review FROM scores').fetchone()[0],'Correct')

    def test_failed_attempt_counts_against_accuracy(self):
        item=dict(strategy='full',error='failure',metrics={},case={'expected_source':'none'},seconds=None,review='Unreviewed')
        summary=portal.metrics_summary([item],'full')
        self.assertEqual(summary['action'],0)
        self.assertEqual(summary['errors'],1)

    def test_live_mode_never_substitutes_samples(self):
        with patch.dict('os.environ',{'OPENAI_API_KEY':''}):
            result=self.post('/workspace/',question=portal.SAMPLES[0]['question'],appointment_type='Temporary appointment',mode='live',strategy='retrieval')
        self.assertIn(b'Set the OPENAI_API_KEY',result.data)
        self.assertNotIn(b'id="response"',result.data)

if __name__=='__main__': unittest.main()
