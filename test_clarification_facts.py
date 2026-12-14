import unittest
import app
from offline_guidance import respond

class ClarificationFactsTests(unittest.TestCase):
    def fields(self, text):
        return app.parse_fields(respond(app.load_prompt(), text, 'Fixed-term appointment'))

    def test_latest_full_pay_replaces_original_unpaid(self):
        f = self.fields('Will my upcoming period of special leave without pay stop my annual leave credits? I have not specified its duration.\nAdditional details: The special leave will last 1 month, it will be full pay,')
        self.assertEqual(f['action'], 'ANSWER')
        self.assertEqual(f['source'], 'Rule 5.5(f)')
        self.assertIn('does not apply', f['response'])

    def test_duration_boundary_and_missing_details(self):
        for duration, expected in [('one month', 'does not exceed'), ('two months', 'exceeds one month')]:
            f = self.fields('Will upcoming unpaid special leave stop annual leave credits? Additional details: It will last ' + duration)
            self.assertEqual(f['action'], 'ANSWER')
            self.assertIn(expected, f['response'])
        self.assertEqual(self.fields('Will upcoming unpaid special leave stop annual leave credits?')['action'], 'CLARIFY')

    def test_advance_latest_amount_and_limits(self):
        original = 'I need advance annual leave before my appointment ends. Would my remaining service be enough to accrue it? '
        for days, credits, expected in [(7,30,'meet'), (11,30,'exceeds'), (7,3,'less than')]:
            f = self.fields(original + f'I need {days} days of advance leave, my appointment end date is December 1st, 2028, I will have accrued 50 days. Additional details: I will have accrued {credits} days.')
            self.assertEqual(f['action'], 'ANSWER')
            self.assertIn(expected, f['response'])
            self.assertIn(f'{credits} days you say', f['response'])
            self.assertEqual(f['source'], 'Rule 5.3(f)')
