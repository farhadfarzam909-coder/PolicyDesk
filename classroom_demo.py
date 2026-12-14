"""Run the offline classroom prototype without credentials or API requests."""
import sys
import webbrowser
from werkzeug.serving import make_server
from app import app, load_prompt

app.config['CLASSROOM_DEMO'] = True


def main():
    load_prompt()
    server = make_server('127.0.0.1', 5052, app, threaded=True)
    url = 'http://127.0.0.1:5052/workspace/'
    print('PolicyDesk classroom demo: local policy routing, no API key required.')
    print(f'Open {url}')
    print('Keep this window open. Press Control-C to stop.')
    if '--no-browser' not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
