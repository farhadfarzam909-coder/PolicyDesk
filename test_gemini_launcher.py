import io
import json
import os
import unittest
import urllib.error
from unittest.mock import patch
from launch_gemini import check_google_access

class GoogleAccessTests(unittest.TestCase):
    def test_native_header_and_models(self):
        payload={'models':[{'name':'models/test-model','supportedGenerationMethods':['generateContent']}]}
        with patch('urllib.request.urlopen') as urlopen:
            urlopen.return_value.__enter__.return_value=io.StringIO(json.dumps(payload))
            models,error=check_google_access('synthetic-secret')
            request=urlopen.call_args.args[0]
            self.assertEqual(request.get_header('X-goog-api-key'),'synthetic-secret')
            self.assertNotIn('synthetic-secret',request.full_url)
            self.assertEqual(models,{'test-model'})
            self.assertIsNone(error)

    def test_google_failure_is_redacted(self):
        payload={'error':{'status':'INVALID_ARGUMENT','message':'API key not valid: synthetic-secret','details':[{'reason':'API_KEY_INVALID'}]}}
        exc=urllib.error.HTTPError('https://generativelanguage.googleapis.com',400,'Bad request',{},io.BytesIO(json.dumps(payload).encode()))
        with patch.dict(os.environ,AI_PROVIDER='gemini'),patch('urllib.request.urlopen',side_effect=exc):
            models,error=check_google_access('synthetic-secret')
            self.assertIsNone(models)
            self.assertIn('API_KEY_INVALID',error)
            self.assertNotIn('synthetic-secret',error)
