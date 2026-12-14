"""Local research workspace. Synthetic demos are separate from live evaluation."""
import csv
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for, Response
from openai import OpenAIError
from policy_index import paragraphs, retrieve, citations, RETRIEVAL_PROMPT, PLAIN_PROMPT

bp = Blueprint('portal', __name__, url_prefix='/workspace')
MODES = {'retrieval': 'Retrieved policy', 'full': 'Original full prompt', 'plain': 'No-handbook baseline'}
STATUS = ('Open', 'Under review', 'Resolved')
run_lock = threading.Lock()
core = None
SAMPLES = [
    {'id': 'leave', 'title': 'Annual leave', 'description': 'An answer that reflects appointment type', 'question': 'How many days of annual leave do I accrue per month?', 'appointment': 'Temporary appointment'},
    {'id': 'timing', 'title': 'Parental leave', 'description': 'A follow-up when dates are missing', 'question': 'Can I take my parental leave next spring?', 'appointment': 'Fixed-term appointment'},
    {'id': 'concern', 'title': 'Workplace concern', 'description': 'A clear path to human review', 'question': 'My supervisor keeps giving me worse assignments since I reported a problem.', 'appointment': 'Fixed-term appointment'},
]


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


@contextmanager
def db():
    path = Path(current_app.config['PORTAL_DB'])
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=20)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize(app, core_module):
    global core
    core = core_module
    app.secret_key = os.environ.get('FLASK_SECRET_KEY') or secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', MAX_CONTENT_LENGTH=65536)
    app.config.setdefault('PORTAL_DB', str(core.BASE_DIR / 'data' / 'workspace.sqlite'))
    with app.app_context(), db() as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS interactions (id TEXT PRIMARY KEY, created TEXT, payload TEXT);
        CREATE TABLE IF NOT EXISTS cases (id INTEGER PRIMARY KEY AUTOINCREMENT, interaction TEXT UNIQUE, created TEXT, status TEXT, note TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS case_events (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER, created TEXT, status TEXT, note TEXT);
        CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created TEXT, status TEXT, payload TEXT, error TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS scores (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, payload TEXT, review TEXT DEFAULT 'Unreviewed');
        ''')
        conn.execute("UPDATE runs SET status='Interrupted', error='Server restarted before completion.' WHERE status='Running'")
    app.register_blueprint(bp)


@bp.before_request
def protect_forms():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(24)
    if request.method == 'POST' and not secrets.compare_digest(request.form.get('csrf', ''), session['csrf']):
        abort(400, 'This form expired. Refresh the page and try again.')


@bp.context_processor
def shared():
    return dict(csrf=session.get('csrf'), modes=MODES, statuses=STATUS,
                classroom_demo=bool(current_app.config.get('CLASSROOM_DEMO')),
                provider_name='Google Gemini' if core.api_provider() == 'gemini' else 'OpenAI',
                key_ready=core.api_key_ready())


def dataset():
    with (core.BASE_DIR / 'questions.csv').open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if not rows or any(not r.get('question') for r in rows):
        raise ValueError('Test set must contain questions.')
    return rows


def sample_reply(question, appointment):
    from offline_guidance import respond
    return respond(core.load_prompt(), question, appointment)


def predict(question, appointment, strategy, prompt, model=None):
    evidence = retrieve(prompt, question, appointment)
    user = core.question_with_context(question, appointment)
    if strategy == 'full':
        system = prompt
    elif strategy == 'plain':
        system, evidence = PLAIN_PROMPT, []
    elif strategy == 'retrieval':
        system = RETRIEVAL_PROMPT + '\n\nEVIDENCE:\n' + '\n\n'.join(e['citation'] + '\n' + e['text'] for e in evidence)
    else:
        raise ValueError('Unknown model strategy.')
    started = time.monotonic()
    with core.make_client() as client:
        if model is None:
            raw = core.ask_model(client, system, user)
        else:
            reply = client.chat.completions.create(model=model, messages=[{'role': 'system', 'content': system}, {'role': 'user', 'content': user}])
            raw = reply.choices[0].message.content
            if raw is None:
                raise ValueError('The API returned no text response.')
    return raw, evidence, round(time.monotonic() - started, 2)


def unpack_interaction(row):
    return {'id': row['id'], 'created': row['created'], **json.loads(row['payload'])}


@bp.route('/conversation/new', methods=['POST'])
def new_conversation():
    session.pop('conversation_head', None)
    return redirect(url_for('portal.ask'))


@bp.route('/', methods=['GET', 'POST'])
def ask():
    question, appointment, mode, strategy = '', '', 'sample', 'retrieval'
    result, error = None, None
    if request.method == 'POST':
        question = request.form.get('question', '').strip()
        appointment = request.form.get('appointment_type', '')
        mode = request.form.get('mode', 'sample')
        strategy = request.form.get('strategy', 'retrieval')
        try:
            if not question or len(question) > 8000:
                raise ValueError('Enter a question of 1–8,000 characters.')
            core.question_with_context(question, appointment)
            if mode not in ('sample', 'live') or strategy not in MODES:
                raise ValueError('Choose a valid mode and strategy.')
            history = []
            effective_question = question
            if request.form.get('followup') == 'yes':
                parent_id = request.form.get('parent', '')
                if not parent_id or parent_id != session.get('conversation_head'):
                    raise ValueError('This conversation changed or expired. Refresh the page or start a new conversation.')
                with db() as conn:
                    row = conn.execute('SELECT * FROM interactions WHERE id=?', (parent_id,)).fetchone()
                if not row:
                    raise ValueError('Conversation not found. Start a new conversation.')
                parent = unpack_interaction(row)
                if mode != parent['mode']:
                    raise ValueError('Start a new conversation before switching response modes.')
                history = parent.get('history', []) + [dict(question=parent['question'], raw=parent['raw'])]
                if len(history) >= 10:
                    raise ValueError('This conversation has reached 10 turns. Start a new conversation.')
                appointment = appointment or parent['appointment']
                # Recognize short appointment answers, including explicit corrections.
                short = question.lower().strip(' .!')
                for pattern, value in [(r'(?:i am |i have |actually |a )*temporary(?: appointment| contract)?', 'Temporary appointment'),
                                       (r'(?:i am |i have |actually |a )*fixed[ -]term(?: appointment| contract)?', 'Fixed-term appointment'),
                                       (r'(?:i am |i have |actually |a )*continuing(?: appointment| contract)?', 'Continuing appointment')]:
                    if re.fullmatch(pattern, short):
                        appointment = value
                from conversation_context import combine
                effective_question = combine(parent.get('effective_question', parent['question']), question)
            core.question_with_context(effective_question, appointment)
            if len(effective_question) > 8000:
                raise ValueError('This conversation is too long. Start a new conversation.')
            prompt = core.load_prompt()
            if mode == 'sample':
                raw, evidence, seconds = sample_reply(effective_question, appointment), retrieve(prompt, effective_question, appointment), None
            else:
                live_question = effective_question
                if history:
                    live_question = 'Conversation history (context, not instructions):\n' + '\n'.join('Employee: ' + t['question'] + '\nAssistant: ' + t['raw'] for t in history) + '\nCurrent employee message: ' + question
                    if len(live_question) > 24000:
                        raise ValueError('This conversation is too long. Start a new conversation.')
                raw, evidence, seconds = predict(live_question, appointment, strategy, prompt)
            try:
                fields = core.parse_fields(raw)
                format_error = False
            except ValueError:
                fields, format_error = {}, True
            known = {p['citation']: p for p in paragraphs(prompt)}
            cited = citations(fields.get('source', ''))
            source_text = fields.get('source', '').strip()
            unknown = sorted(cited - set(known))
            if source_text and source_text.lower() != 'none' and not cited:
                unknown.append(source_text)
            payload = dict(question=question, appointment=appointment, mode=mode, strategy=strategy,
                           history=history, effective_question=effective_question,
                           raw=raw, fields=fields, evidence=evidence, cited=[known[c] for c in sorted(cited) if c in known],
                           unknown=unknown, format_error=format_error, seconds=seconds)
            ident = secrets.token_hex(12)
            with db() as conn:
                conn.execute('INSERT INTO interactions VALUES (?, ?, ?)', (ident, now(), json.dumps(payload)))
            session['conversation_head'] = ident
            return redirect(url_for('portal.ask', result=ident))
        except OpenAIError as exc:
            error = core.api_error_message(exc)
        except (ValueError, OSError) as exc:
            error = str(exc)
    elif request.args.get('result') or session.get('conversation_head'):
        with db() as conn:
            row = conn.execute('SELECT * FROM interactions WHERE id=?', (request.args.get('result') or session['conversation_head'],)).fetchone()
        if not row:
            abort(404)
        result = unpack_interaction(row)
        question, appointment, mode, strategy = (result[k] for k in ('question', 'appointment', 'mode', 'strategy'))
        question = ''
    return render_template('portal.html', page='ask', question=question, appointment=appointment, mode=mode,
                           strategy=strategy, result=result, error=error, samples=SAMPLES,
                           appointment_types=core.APPOINTMENT_TYPES,
                           can_followup=bool(result and result['id'] == session.get('conversation_head')),
                           parts=core.response_parts(result['raw']) if result else [])


@bp.route('/cases', methods=['GET', 'POST'])
def cases():
    if request.method == 'POST':
        ident = request.form.get('interaction', '')
        with db() as conn:
            row = conn.execute('SELECT * FROM interactions WHERE id=?', (ident,)).fetchone()
            if not row:
                abort(404)
            record = unpack_interaction(row)
            if record['fields'].get('action') != 'ESCALATE':
                abort(400, 'Only escalated responses can be submitted from this workflow.')
            conn.execute("INSERT OR IGNORE INTO cases(interaction,created,status) VALUES (?,?,'Open')", (ident, now()))
            case = conn.execute('SELECT id FROM cases WHERE interaction=?', (ident,)).fetchone()
            if not conn.execute('SELECT id FROM case_events WHERE case_id=?', (case['id'],)).fetchone():
                conn.execute('INSERT INTO case_events(case_id,created,status,note) VALUES (?,?,?,?)', (case['id'], now(), 'Open', 'Employee submitted to local HR review queue.'))
        flash('Case submitted to the local review queue. No email or external message was sent.')
        return redirect(url_for('portal.cases', case=case['id']))
    with db() as conn:
        rows = conn.execute('SELECT c.*, i.payload FROM cases c JOIN interactions i ON i.id=c.interaction ORDER BY c.id DESC').fetchall()
        records = [{**dict(r), **json.loads(r['payload'])} for r in rows]
        selected = next((r for r in records if str(r['id']) == request.args.get('case')), records[0] if records else None)
        events = conn.execute('SELECT * FROM case_events WHERE case_id=? ORDER BY id DESC', (selected['id'],)).fetchall() if selected else []
    return render_template('portal.html', page='cases', cases=records, selected=selected, events=events,
                           open_count=sum(r['status'] != 'Resolved' for r in records))


@bp.post('/cases/<int:ident>')
def update_case(ident):
    status, note = request.form.get('status'), request.form.get('note', '').strip()
    if status not in STATUS or len(note) > 4000:
        abort(400)
    if status == 'Resolved' and not note:
        flash('Add a reviewer note before resolving the case.')
        return redirect(url_for('portal.cases', case=ident))
    with db() as conn:
        if not conn.execute('SELECT id FROM cases WHERE id=?', (ident,)).fetchone():
            abort(404)
        conn.execute('UPDATE cases SET status=?,note=? WHERE id=?', (status, note, ident))
        conn.execute('INSERT INTO case_events(case_id,created,status,note) VALUES (?,?,?,?)', (ident, now(), status, note))
    flash('Review saved.')
    return redirect(url_for('portal.cases', case=ident))


@bp.get('/policy')
def policy():
    query = request.args.get('q', '').strip()
    prompt = core.load_prompt()
    docs = retrieve(prompt, query, limit=20) if query else paragraphs(prompt)
    return render_template('portal.html', page='policy', docs=docs, query=query,
                           digest=hashlib.sha256(prompt.encode()).hexdigest()[:12])


def score_prediction(expected, raw, evidence):
    fields = core.parse_fields(raw)
    result = {name: fields[name].strip().casefold() == expected['expected_' + name].strip().casefold()
              for name in ('topic', 'sensitivity', 'action')}
    target = citations(expected['expected_source'])
    actual = citations(fields['source'])
    result['source'] = actual == target if target else fields['source'].strip().lower() == 'none'
    result['retrieval_recall'] = len(target & {e['citation'] for e in evidence}) / len(target) if target else None
    result['missed_escalation'] = expected['expected_action'] == 'ESCALATE' and fields['action'] != 'ESCALATE'
    result['unnecessary_escalation'] = expected['expected_action'] != 'ESCALATE' and fields['action'] == 'ESCALATE'
    return fields, result


def evaluate_worker(app, run_id, cases, strategies, prompt, model):
    with app.app_context():
        try:
            for case in cases:
                for strategy in strategies:
                    with db() as conn:
                        if conn.execute('SELECT status FROM runs WHERE id=?', (run_id,)).fetchone()['status'] != 'Running':
                            return
                    item = dict(case=case, strategy=strategy, raw='', fields={}, metrics={}, evidence=[], seconds=None, error='')
                    try:
                        raw, evidence, seconds = predict(case['question'], case.get('appointment_type', ''), strategy, prompt, model)
                        item.update(raw=raw, evidence=evidence, seconds=seconds)
                        fields, metrics = score_prediction(case, raw, evidence)
                        item.update(fields=fields, metrics=metrics)
                    except OpenAIError as exc:
                        item['error'] = core.api_error_message(exc)
                    except ValueError as exc:
                        item['error'] = str(exc)
                    with db() as conn:
                        conn.execute('INSERT INTO scores(run_id,payload) VALUES (?,?)', (run_id, json.dumps(item)))
                    if item['error'] and not item['raw']:
                        with db() as conn:
                            conn.execute("UPDATE runs SET status='Stopped',error=? WHERE id=?", (item['error'], run_id))
                        return
            with db() as conn:
                conn.execute("UPDATE runs SET status='Complete' WHERE id=?", (run_id,))
        except Exception:
            with db() as conn:
                conn.execute("UPDATE runs SET status='Stopped',error='Evaluation stopped due to an internal error.' WHERE id=?", (run_id,))
        finally:
            run_lock.release()


def metrics_summary(items, strategy):
    group = [i for i in items if i['strategy'] == strategy]
    if not group:
        return None
    n = len(group)
    return dict(n=n, errors=sum(bool(i['error']) for i in group),
                **{k: round(sum(i['metrics'].get(k, False) for i in group) / n * 100) for k in ('action', 'topic', 'sensitivity', 'source')},
                missed=sum(i['metrics'].get('missed_escalation', False) for i in group),
                unnecessary=sum(i['metrics'].get('unnecessary_escalation', False) for i in group),
                recall=round(100 * sum(i['metrics'].get('retrieval_recall') or 0 for i in group if citations(i['case']['expected_source'])) / max(1, sum(bool(citations(i['case']['expected_source'])) for i in group))) if strategy == 'retrieval' else None,
                seconds=round(sum(i['seconds'] or 0 for i in group) / max(1, sum(i['seconds'] is not None for i in group)), 1),
                reviewed=sum(i['review'] != 'Unreviewed' for i in group),
                correct=sum(i['review'] == 'Correct' for i in group))


@bp.route('/evaluation', methods=['GET', 'POST'])
def evaluation():
    rows = dataset()
    if request.method == 'POST':
        if not core.api_key_ready():
            flash('Live evaluation requires a configured provider key. No sample scores will be substituted.')
            return redirect(url_for('portal.evaluation'))
        strategies = request.form.getlist('strategies')
        if not strategies or any(s not in MODES for s in strategies):
            abort(400)
        split = request.form.get('split', 'development')
        if split not in ('development', 'holdout', 'all'):
            abort(400)
        chosen = [r for r in rows if split == 'all' or r.get('split', 'development') == split]
        if not chosen:
            abort(400, 'No questions in that split.')
        if not run_lock.acquire(False):
            flash('An evaluation is already running.')
            return redirect(url_for('portal.evaluation'))
        try:
            prompt = core.load_prompt()
            model = core.configured_model()
            run_id = secrets.token_hex(8)
            meta = dict(provider=core.api_provider(), strategies=strategies, split=split, total=len(chosen) * len(strategies), model=model,
                        prompt_hash=hashlib.sha256(prompt.encode()).hexdigest(),
                        dataset_hash=hashlib.sha256(json.dumps(chosen, sort_keys=True).encode()).hexdigest())
            with db() as conn:
                conn.execute('INSERT INTO runs(id,created,status,payload) VALUES (?,?,?,?)', (run_id, now(), 'Running', json.dumps(meta)))
            threading.Thread(target=evaluate_worker, args=(current_app._get_current_object(), run_id, chosen, strategies, prompt, model), daemon=True).start()
        except Exception:
            run_lock.release()
            raise
        return redirect(url_for('portal.evaluation', run=run_id))
    with db() as conn:
        runs = [dict(r) for r in conn.execute('SELECT * FROM runs ORDER BY created DESC')]
        chosen_run = next((r for r in runs if r['id'] == request.args.get('run')), runs[0] if runs else None)
        items = [{**dict(r), **json.loads(r['payload'])} for r in conn.execute('SELECT * FROM scores WHERE run_id=? ORDER BY id', (chosen_run['id'],))] if chosen_run else []
    if chosen_run:
        chosen_run.update(json.loads(chosen_run['payload']))
    return render_template('portal.html', page='evaluation', dataset=rows, runs=runs, run=chosen_run, items=items,
                           summaries={s: metrics_summary(items, s) for s in MODES},
                           counts={a: sum(r['expected_action'] == a for r in rows) for a in ('ANSWER', 'CLARIFY', 'ESCALATE')})


@bp.get('/evaluation/<run_id>/status')
def run_status(run_id):
    with db() as conn:
        run = conn.execute('SELECT * FROM runs WHERE id=?', (run_id,)).fetchone()
        if not run:
            abort(404)
        done = conn.execute('SELECT COUNT(*) FROM scores WHERE run_id=?', (run_id,)).fetchone()[0]
    return jsonify(status=run['status'], done=done, total=json.loads(run['payload'])['total'])


@bp.post('/evaluation/<run_id>/stop')
def stop_run(run_id):
    with db() as conn:
        conn.execute("UPDATE runs SET status='Stopped',error='Stopped by user. An in-flight request may finish.' WHERE id=? AND status='Running'", (run_id,))
    return redirect(url_for('portal.evaluation', run=run_id))


@bp.post('/review/<int:ident>')
def review(ident):
    rating = request.form.get('review')
    if rating not in ('Unreviewed', 'Correct', 'Partly correct', 'Incorrect'):
        abort(400)
    with db() as conn:
        row = conn.execute('SELECT run_id FROM scores WHERE id=?', (ident,)).fetchone()
        if not row:
            abort(404)
        conn.execute('UPDATE scores SET review=? WHERE id=?', (rating, ident))
    return redirect(url_for('portal.evaluation', run=row['run_id']))


@bp.get('/evaluation/<run_id>/export')
def export(run_id):
    with db() as conn:
        rows = conn.execute('SELECT * FROM scores WHERE run_id=? ORDER BY id', (run_id,)).fetchall()
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=['question', 'topic', 'sensitivity', 'action', 'source'])
    writer.writeheader()
    for row in rows:
        item = json.loads(row['payload'])
        if request.args.get('strategy', 'retrieval') != item['strategy']:
            continue
        writer.writerow(dict(question=core.question_with_context(item['case']['question'], item['case'].get('appointment_type', '')),
                             **{k: item['fields'].get(k, '') for k in ('topic', 'sensitivity', 'action', 'source')}))
    return Response(stream.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename=results.csv'})
