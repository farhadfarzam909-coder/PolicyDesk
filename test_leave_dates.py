import unittest
import app
from conversation_context import combine
from leave_dates import check_schedule
from offline_guidance import respond

class FollowupTests(unittest.TestCase):
    def test_reported_followup(self):
        message = ('Topic: Parental leave\nSensitivity: AMBIGUOUS\nAction: CLARIFY\nResponse: What dates?\nSource: none\n'
                   'my child birth date was november 01 , 2026. I have not taken any parental leave this business year. '
                   'my proposed start date is nov 01, 2026 until January 31, 2027.')
        combined = combine('Can I take my parental leave next spring?', message)
        self.assertNotIn('Response:', combined)
        fields = app.parse_fields(respond(app.load_prompt(), combined, 'Fixed-term appointment'))
        self.assertEqual(fields['action'], 'ANSWER')
        self.assertIn('92 calendar days', fields['response'])
        self.assertIn('not eligibility', fields['response'])

    def test_new_question_does_not_inherit_old_accrual_intent(self):
        combined = combine('How much annual leave do I accrue?', 'How many weeks of parental leave do I get when my child is born?')
        fields = app.parse_fields(respond(app.load_prompt(), combined))
        self.assertEqual(fields['source'], 'Rule 6.3(a)(i); Rule 6.3(a)(ii)')

    def test_dates_across_turns(self):
        question = combine('Can I start parental leave next spring?', 'My child was born on November 1, 2026.')
        self.assertEqual(check_schedule(question, app.load_prompt())[0], 'CLARIFY')
        question = combine(question, 'Start December 15, 2026 until February 15, 2027.')
        action, response, source = check_schedule(question, app.load_prompt())
        self.assertEqual(action, 'ANSWER')
        self.assertIn('63 calendar days', response)

    def test_invalid_and_outside_window(self):
        for text in ('Birth February 30, 2026. Start March 1, 2026 until April 1, 2026.',
                     'Birth November 1, 2026. Start December 15, 2026 until December 1, 2026.'):
            self.assertEqual(check_schedule(text, app.load_prompt())[0], 'CLARIFY')
        action, response, source = check_schedule('Birth November 1, 2026. Start December 1, 2027 until December 31, 2027.', app.load_prompt())
        self.assertEqual(action, 'ANSWER')
        self.assertIn('extends beyond', response)
