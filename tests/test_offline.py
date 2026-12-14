import unittest
import app
from offline_guidance import respond

class OfflineTests(unittest.TestCase):
    def test_parental_entitlement_paraphrases(self):
        questions = [
            'what parental leave do i receive with a new child?',
            'What time off is available when becoming a parent?',
            'How much leave do I get for adopting a child?',
            'I am becoming a father. What leave is available?',
            'What leave is offered for a new baby?',
            'May I get parental leave?',
            'We are welcoming a child. What time off do I receive?',
            'My child was born. What leave am I entitled to?',
            'What leave can a new mother receive?',
        ]
        for question in questions:
            with self.subTest(question=question):
                fields = app.parse_fields(respond(app.load_prompt(), question, 'Fixed-term appointment'))
                self.assertEqual(fields['topic'], 'Parental leave')
                self.assertEqual(fields['action'], 'ANSWER')
                self.assertEqual(fields['source'], 'Rule 6.3(a)(i)' if 'adopting' in question else 'Rule 6.3(a)(i); Rule 6.3(a)(ii)')
                self.assertIn('Sixteen weeks', fields['response'])

    def test_parental_timing_and_contract_boundaries(self):
        for question in ('Can I take my parental leave next spring?',
                         'Can I start my 16 weeks of parental leave in May?',
                         'When can I get leave for my new child?'):
            fields = app.parse_fields(respond(app.load_prompt(), question))
            self.assertEqual(fields['topic'], 'Parental leave')
            self.assertEqual(fields['action'], 'CLARIFY')
        fields = app.parse_fields(respond(app.load_prompt(), 'What leave do I receive with a new child?', 'Consultant / Individual contractor'))
        self.assertEqual(fields['action'], 'ESCALATE')

    def test_related_policy_questions(self):
        cases = [
            ('May I work for another company?', 'Conduct', 'Regulation 1.2(o)'),
            ('Can I have a side hustle?', 'Conduct', 'Regulation 1.2(o)'),
            ('How many public holidays do we get?', 'Leave', 'Rule 5.2(a)'),
            ('Can unused vacation roll over to next year?', 'Leave', 'Rule 5.3(b)(ii)'),
            ('Can I take half a day of vacation?', 'Leave', 'Rule 5.3(c)(i)'),
            ('Will I be paid if absent without permission?', 'Leave', 'Rule 5.3(e)'),
            ('How long is leave for a new baby?', 'Parental leave', 'Rule 6.3(a)(i)'),
            ('Does vacation accrue during parental leave?', 'Parental leave', 'Rule 6.3(e)'),
        ]
        for question, topic, source in cases:
            with self.subTest(question=question):
                raw = respond(app.load_prompt(), question, 'Fixed-term appointment')
                fields = app.parse_fields(raw)
                self.assertEqual(len(raw.splitlines()), 5)
                self.assertEqual(fields['topic'], topic)
                self.assertEqual(fields['action'], 'ANSWER')
                self.assertIn(source, fields['source'])

    def test_multiple_leave_intents_clarify(self):
        fields = app.parse_fields(respond(app.load_prompt(), 'Can unused annual leave carry over and can I take half-days?'))
        self.assertEqual(fields['action'], 'CLARIFY')

    def test_sensitive_question_overrides_routine_intent(self):
        fields = app.parse_fields(respond(app.load_prompt(), 'My manager threatened me when I asked about unused vacation carryover'))
        self.assertEqual(fields['action'], 'ESCALATE')
        self.assertEqual(fields['source'], 'none')

    def test_outside_employment(self):
        for question in ('Can I take a second job on weekends?', 'May I do freelance work?', 'Is outside employment allowed?'):
            with self.subTest(question=question):
                fields = app.parse_fields(respond(app.load_prompt(), question, 'Fixed-term appointment'))
                self.assertEqual(fields['topic'], 'Conduct')
                self.assertEqual(fields['sensitivity'], 'ROUTINE')
                self.assertEqual(fields['action'], 'ANSWER')
                self.assertEqual(fields['source'], 'Regulation 1.2(o)')

    def test_outside_employment_requires_policy_support(self):
        fields = app.parse_fields(respond('', 'Can I take a second job?'))
        self.assertEqual(fields['action'], 'ESCALATE')
        self.assertEqual(fields['source'], 'none')

    def test_outside_employment_contractor_and_sensitive_case(self):
        for question, appointment in (('Can I take a second job?', 'Consultant / Individual contractor'), ('My manager threatened me over a second job', 'Fixed-term appointment')):
            fields = app.parse_fields(respond(app.load_prompt(), question, appointment))
            self.assertEqual(fields['action'], 'ESCALATE')

    def test_paraphrase_accrual(self):
        fields=app.parse_fields(respond(app.load_prompt(),'How much vacation do I earn each month?','Temporary appointment'))
        self.assertEqual(fields['source'],'Rule 5.3(a)(i)')
        self.assertEqual(fields['action'],'ANSWER')

    def test_unfair_treatment_escalates(self):
        fields=app.parse_fields(respond(app.load_prompt(),'my supervisor is not treating me fairly'))
        self.assertEqual(fields['action'],'ESCALATE')
        self.assertEqual(fields['sensitivity'],'SENSITIVE')

    def test_unrelated_question_does_not_invent(self):
        fields=app.parse_fields(respond(app.load_prompt(),'Explain quantum computing'))
        self.assertEqual(fields['action'],'ESCALATE')
        self.assertEqual(fields['source'],'none')

    def test_search_matches_are_not_verified_answers(self):
        fields=app.parse_fields(respond(app.load_prompt(),'Tell me about special leave'))
        self.assertEqual(fields['action'],'CLARIFY')
        self.assertEqual(fields['source'],'none')
