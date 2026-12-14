"""Launch Google Gemini with credentials kept only in this process environment."""
import getpass
import os
import webbrowser
import json
import urllib.request
import urllib.error
from types import SimpleNamespace
from werkzeug.serving import make_server
from app import app, load_prompt, configured_model, make_client, api_error_message
from openai import OpenAIError


def check_google_access(key):
    """Check a native endpoint; return only safe status and model identifiers."""
    request = urllib.request.Request(
        'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000',
        headers={'x-goog-api-key': key})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read())
        except (ValueError, UnicodeError):
            data = {}
        error = data.get('error', {}) if isinstance(data, dict) else {}
        if not isinstance(error, dict):
            error = {}
        allowed = {'API_KEY_INVALID', 'API_KEY_EXPIRED', 'API_KEY_SERVICE_BLOCKED',
                   'API_KEY_HTTP_REFERRER_BLOCKED', 'API_KEY_IP_ADDRESS_BLOCKED',
                   'SERVICE_DISABLED', 'BILLING_DISABLED', 'CONSUMER_INVALID',
                   'INVALID_ARGUMENT', 'PERMISSION_DENIED', 'UNAUTHENTICATED',
                   'RESOURCE_EXHAUSTED', 'NOT_FOUND', 'FAILED_PRECONDITION'}
        codes = [error.get('status')]
        codes += [d.get('reason') for d in error.get('details', []) if isinstance(d, dict)]
        safe_codes = sorted({code for code in codes if isinstance(code, str) and code in allowed})
        explanation = api_error_message(SimpleNamespace(status_code=exc.code, body=data))
        if 'Restart the updated' in explanation:
            explanation = 'Google rejected the native key check before any question was sent.'
        return None, f"HTTP {exc.code}; Google code: {', '.join(safe_codes) or 'not provided'}. {explanation}"
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None, 'Could not complete the Google key check. Check your network or pasted key formatting.'
    return {m.get('name', '').removeprefix('models/') for m in data.get('models', [])
            if 'generateContent' in m.get('supportedGenerationMethods', [])}, None


def main():
    os.environ['AI_PROVIDER'] = 'gemini'
    load_prompt()
    # Reserve the port before requesting a secret.
    server = make_server('127.0.0.1', 5053, app, threaded=True)
    try:
        print('PolicyDesk — Google Gemini live demo')
        print('Requests send your question and policy text to Google. Use synthetic questions.')
        print('Free-tier limits apply; billing depends on your Google project settings.')
        if not os.environ.get('GEMINI_API_KEY'):
            if not __import__('sys').stdin.isatty():
                raise ValueError('Open this launcher in Terminal to enter your key privately.')
            key = getpass.getpass('Paste Gemini API key (hidden): ').strip()
            if not key:
                raise ValueError('No key entered. Reopen the launcher to try again.')
            os.environ['GEMINI_API_KEY'] = key
        print('Checking key and model access with Google...')
        models, error = check_google_access(os.environ['GEMINI_API_KEY'])
        if error:
            print(error)
            print('You can share the diagnostic above. Do not share your key.')
            input('Press Enter to close. ')
            return
        if configured_model() not in models:
            print('Google accepted the key, but the configured model is not available.')
            print('Available text models:', ', '.join(sorted(models)))
            print('Share these model names so the app can use an available model.')
            input('Press Enter to close. ')
            return
        print('Key accepted and model listed. A generated response still needs testing.')
        print('Model:', configured_model())
        print('Key entered; connection is not yet verified. Submit one question in Live AI mode first.')
        print('Open http://127.0.0.1:5053/workspace/ — keep this window open.')
        webbrowser.open('http://127.0.0.1:5053/workspace/')
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        print('Could not start:', exc)
        raise SystemExit(1)
