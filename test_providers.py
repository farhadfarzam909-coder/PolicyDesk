import os
import unittest
from unittest.mock import patch
import app

class ProviderTests(unittest.TestCase):
    def test_gemini_routes_key_only_to_google(self):
        with patch.dict(os.environ, {'AI_PROVIDER':'gemini','GEMINI_API_KEY':'synthetic-test-key'}, clear=True), patch.object(app, 'OpenAI') as client:
            app.make_client()
            self.assertEqual(client.call_args.kwargs['base_url'], 'https://generativelanguage.googleapis.com/v1beta/openai/')
            self.assertEqual(client.call_args.kwargs['api_key'], 'synthetic-test-key')
            self.assertTrue(app.api_key_ready())
            self.assertEqual(app.configured_model(), 'gemini-3.1-flash-lite')

    def test_openai_key_does_not_enable_gemini(self):
        with patch.dict(os.environ, {'AI_PROVIDER':'gemini','OPENAI_API_KEY':'synthetic-test-key'}, clear=True):
            self.assertFalse(app.api_key_ready())
            with self.assertRaisesRegex(ValueError, 'GEMINI_API_KEY'):
                app.make_client()

    def test_classroom_blocks_configured_gemini(self):
        with patch.dict(os.environ, {'AI_PROVIDER':'gemini','GEMINI_API_KEY':'synthetic-test-key'}, clear=True), patch.dict(app.app.config, CLASSROOM_DEMO=True), patch.object(app, 'OpenAI') as client:
            self.assertFalse(app.api_key_ready())
            with self.assertRaises(ValueError):
                app.make_client()
            client.assert_not_called()

    def test_gemini_sends_original_prompt_unchanged(self):
        with patch.dict(os.environ, {'AI_PROVIDER':'gemini'}, clear=True), patch.object(app, 'OpenAI') as factory:
            client = factory.return_value
            client.chat.completions.create.return_value.choices[0].message.content = 'response'
            prompt = app.load_prompt()
            app.ask_model(client, prompt, 'Synthetic question')
            args = client.chat.completions.create.call_args.kwargs
            self.assertEqual(args['messages'], [{'role':'system','content':prompt},{'role':'user','content':'Synthetic question'}])
            self.assertEqual(args['model'], 'gemini-3.1-flash-lite')

    def test_gemini_error_hides_raw_secret(self):
        from types import SimpleNamespace
        error = SimpleNamespace(status_code=400, body={"message":"API key not valid. synthetic-secret-must-not-display"})
        with patch.dict(os.environ, {"AI_PROVIDER":"gemini"}, clear=True):
            message = app.api_error_message(error)
            self.assertIn("rejected the API key", message)
            self.assertNotIn("synthetic-secret", message)
