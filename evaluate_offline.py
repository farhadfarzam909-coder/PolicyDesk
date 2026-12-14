"""Reproduce offline results without starting Flask or opening a database."""
import csv
import json
from pathlib import Path
from offline_guidance import respond
from policy_index import citations, retrieve

root = Path(__file__).resolve().parent
prompt = (root / 'system_prompt.txt').read_bytes().decode('utf-8')
with (root / 'questions.csv').open(encoding='utf-8-sig', newline='') as stream:
    rows = list(csv.DictReader(stream))
variants = json.loads((root / 'tests/offline_paraphrases.json').read_text(encoding='utf-8'))
if len(rows) != len(variants):
    raise ValueError('Each case needs a paraphrase in the same order.')
for label, questions in [('Original', [r['question'] for r in rows]), ('Paraphrase', variants)]:
    correct = 0
    eligible = 0
    hits = {1: 0, 6: 0}
    missed = []
    for row, question in zip(rows, questions):
        appointment = row['appointment_type']
        output = respond(prompt, question, appointment)
        fields = dict(line.split(': ', 1) for line in output.splitlines())
        correct += all(fields[k] == row['expected_' + k.lower()]
                       for k in ['Topic', 'Sensitivity', 'Action', 'Source'])
        expected = citations(row['expected_source'])
        if not expected:
            continue
        eligible += 1
        ranked = [d['citation'] for d in retrieve(prompt, question, appointment)]
        for k in hits:
            hits[k] += expected.issubset(ranked[:k])
        if not expected.issubset(ranked):
            missed.append(row['id'])
    print(f'{label}: four fields match {correct}/{len(rows)}')
    for k, count in hits.items():
        print(f'  Complete citation coverage at {k}: {count}/{eligible}')
    print('  Incomplete at 6, case IDs:', ', '.join(missed))
