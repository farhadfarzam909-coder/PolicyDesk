"""Development regression checks, not a held-out model accuracy benchmark."""
import csv
import json
from pathlib import Path
import unittest
import app
from offline_guidance import respond

ROOT = Path(__file__).resolve().parents[1]

class OfflineCoverageTests(unittest.TestCase):
    def test_all_existing_cases_and_paraphrases(self):
        with (ROOT / 'questions.csv').open(newline='') as stream:
            cases = list(csv.DictReader(stream))
        variants = json.loads((ROOT / 'tests/offline_paraphrases.json').read_text())
        self.assertEqual(len(cases), len(variants))
        prompt = app.load_prompt()
        for case, variant in zip(cases, variants):
            for question in (case['question'], variant):
                with self.subTest(case=case['id'], question=question):
                    raw = respond(prompt, question, case['appointment_type'])
                    self.assertEqual(len(raw.splitlines()), 5)
                    fields = app.parse_fields(raw)
                    for field in ('topic', 'sensitivity', 'action', 'source'):
                        self.assertEqual(fields[field], case['expected_' + field], field)

    def test_missing_evidence_and_conflicting_appointment(self):
        fields = app.parse_fields(respond('', 'How many public holidays are there?'))
        self.assertEqual(fields['action'], 'ESCALATE')
        self.assertEqual(fields['source'], 'none')
        fields = app.parse_fields(respond(app.load_prompt(), 'How much vacation do temporary staff earn?', 'Fixed-term appointment'))
        self.assertEqual(fields['action'], 'CLARIFY')
