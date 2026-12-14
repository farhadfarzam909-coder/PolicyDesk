"""Start the local demo, prompting privately for the API key when needed."""
import getpass
import os
import webbrowser

from werkzeug.serving import make_server

from app import app, load_prompt


def main():
    load_prompt()
    print("HR Policy Assistant — live demo")
    print("PolicyDesk workspace. Keep this window open.")
    if not os.environ.get("OPENAI_API_KEY"):
        print("Paste your API key for Live AI, or press Enter for the sample demonstration.")
        print("The key will be hidden and will not be saved.")
        key = getpass.getpass("OpenAI API key: ").strip()
        if key:
            os.environ["OPENAI_API_KEY"] = key
        else:
            print("Sample demonstration enabled. No live AI responses or scores are generated.")
    # Bind before opening the browser so the page is ready when it loads.
    server = make_server("127.0.0.1", 5050, app, threaded=True)
    print("Open http://127.0.0.1:5050/workspace/ if your browser does not open automatically.")
    print("Press Control-C here to stop the demo.")
    webbrowser.open("http://127.0.0.1:5050/workspace/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDemo stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        print(f"Could not start the demo: {exc}")
        raise SystemExit(1)
