import csv
import tempfile
import unittest
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import re

import app as module

REPLY = "Topic: Leave\nSensitivity: Low\nAction: ANSWER\nResponse: <b>Keep this literal</b> & unchanged.\nSource: Policy"


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = patch.object(module, "BASE_DIR", self.root)
        self.base.start()
        self.addCleanup(self.base.stop)
        self.prompt = b"  Original prompt\r\nPreserve all whitespace.\r\n\r\n"
        (self.root / "system_prompt.txt").write_bytes(self.prompt)
        self.client = module.app.test_client()

    def test_prompt_and_question_are_sent_unchanged(self):
        api = MagicMock()
        api.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=REPLY))])
        question = "  My question?\n"
        self.assertEqual(module.ask_model(api, module.load_prompt(), question), REPLY)
        self.assertEqual(api.chat.completions.create.call_args.kwargs["messages"], [
            {"role": "system", "content": self.prompt.decode()},
            {"role": "user", "content": question},
        ])
        self.assertEqual((self.root / "system_prompt.txt").read_bytes(), self.prompt)

    def test_appointment_context_reaches_model_and_selection_persists(self):
        with patch.object(module, "make_client"), patch.object(module, "ask_model", return_value=REPLY) as ask:
            result = self.client.post("/", data={"question": "How much leave?", "appointment_type": "Temporary appointment"})
        self.assertEqual(ask.call_args.args[1], self.prompt.decode())
        self.assertEqual(ask.call_args.args[2], "Employee-provided appointment type: Temporary appointment\n\nQuestion:\nHow much leave?")
        self.assertIn(b'value="Temporary appointment" selected', result.data)

    def test_invalid_appointment_is_rejected_before_api_call(self):
        with patch.object(module, "make_client") as client:
            result = self.client.post("/", data={"question": "Leave?", "appointment_type": "Unrecognized"})
        client.assert_not_called()
        self.assertIn(b"Choose an appointment type", result.data)

    def test_batch_uses_each_rows_appointment_context(self):
        with (self.root / "questions.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["question", "appointment_type"])
            writer.writerows([["Leave?", "Fixed-term appointment"], ["Leave?", "Temporary appointment"]])
        with patch.object(module, "make_client"), patch.object(module, "ask_model", return_value=REPLY) as ask:
            self.client.post("/", data={"operation": "test"})
        sent = [call.args[2] for call in ask.call_args_list]
        self.assertIn("Fixed-term appointment", sent[0])
        self.assertIn("Temporary appointment", sent[1])
        with (self.root / "results.csv").open(newline="") as f:
            self.assertEqual([r["question"] for r in csv.DictReader(f)], sent)

    def test_display_is_literal_and_all_actions_are_colored(self):
        for action, color in module.COLORS.items():
            reply = REPLY.replace("ANSWER", action) + "\n"
            with patch.object(module, "make_client"), patch.object(module, "ask_model", return_value=reply):
                html = self.client.post("/", data={"question": "Leave?"}).get_data(as_text=True)
            content = re.search(r'<pre id="response">(.*?)</pre>', html, re.S).group(1)
            self.assertEqual(unescape(re.sub(r"</?span[^>]*>", "", content)), reply)
            self.assertIn(f'class="{color}"', content)
            self.assertNotIn("<b>", content)

    def test_batch_continues_after_bad_response(self):
        questions = ["Leave, please?", "Bad format?", "Another question?"]
        with (self.root / "questions.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["question"])
            writer.writerows([[q] for q in questions])
        with patch.object(module, "make_client"), patch.object(module, "ask_model", side_effect=[REPLY, "bad", REPLY]) as ask:
            result = self.client.post("/", data={"operation": "test"})
        self.assertEqual(ask.call_count, 3)
        self.assertIn(b"question rows: 2", result.data)
        with (self.root / "results.csv").open(newline="") as f:
            reader = csv.DictReader(f)
            self.assertEqual(reader.fieldnames, ["question", "topic", "sensitivity", "action", "source"])
            rows = list(reader)
        self.assertEqual([row["question"] for row in rows], questions)
        self.assertEqual(rows[0]["action"], "ANSWER")
        self.assertEqual(rows[1]["action"], "")
        self.assertEqual(rows[2]["source"], "Policy")

    def test_missing_prompt_is_explained(self):
        (self.root / "system_prompt.txt").unlink()
        response = self.client.post("/", data={"question": "Hello"})
        self.assertIn(b"Missing system_prompt.txt", response.data)

    def test_missing_key_is_explained(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            response = self.client.post("/", data={"question": "Hello"})
        self.assertIn(b"Set the OPENAI_API_KEY", response.data)

    def test_malformed_response_is_not_rewritten(self):
        with patch.object(module, "make_client"), patch.object(module, "ask_model", return_value="Unexpected text"):
            response = self.client.post("/", data={"question": "Hello"})
        self.assertIn(b"Unexpected text", response.data)
        self.assertIn(b"expected five-line format", response.data)

    def test_invalid_csv_preserves_previous_results(self):
        (self.root / "questions.csv").write_text("wrong_header\nquestion\n")
        (self.root / "results.csv").write_text("previous results")
        response = self.client.post("/", data={"operation": "test"})
        self.assertIn(b"column named question", response.data)
        self.assertEqual((self.root / "results.csv").read_text(), "previous results")


if __name__ == "__main__":
    unittest.main()
