import csv
import os
import re
import tempfile
from pathlib import Path
from threading import Lock

from flask import Flask, render_template, request
from openai import OpenAI, OpenAIError, APIConnectionError, APITimeoutError

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)
batch_lock = Lock()
FIELDS = ("Topic", "Sensitivity", "Action", "Response", "Source")
COLORS = {"ANSWER": "answer", "CLARIFY": "clarify", "ESCALATE": "escalate"}
APPOINTMENT_TYPES = (
    "Fixed-term appointment", "Temporary appointment", "Continuing appointment",
    "Permanent appointment", "Consultant / Individual contractor", "Other", "Not sure",
)


def question_with_context(question, appointment_type=""):
    if appointment_type and appointment_type not in APPOINTMENT_TYPES:
        raise ValueError("Choose an appointment type from the dropdown.")
    if not appointment_type:
        return question
    return f"Employee-provided appointment type: {appointment_type}\n\nQuestion:\n{question}"


def api_error_message(exc):
    """Explain failures without displaying raw API messages or credentials."""
    if api_provider() == "gemini":
        status = getattr(exc, "status_code", None)
        # Inspect provider text internally, but never display raw bodies or keys.
        body = getattr(exc, "body", None)
        details = str(body or "").lower()
        if any(term in details for term in ("api_key_invalid", "api key not valid", "invalid api key", "api_key_expired")):
            return "Gemini rejected the API key. Copy the full key from Google AI Studio, then restart Start Gemini Demo.command and paste it at the hidden prompt. Do not use the key name or project ID."
        if "leaked" in details:
            return "Google reports this key as leaked. Replace it in Google AI Studio and enter the replacement privately through the launcher."
        if any(term in details for term in ("location is not supported", "unsupported location", "region is not supported")):
            return "Gemini is unavailable in the location Google detected for this request. Check your account region and network location in Google AI Studio."
        if any(term in details for term in ("api_key_service_blocked", "service_disabled", "api has not been used", "api is disabled")):
            return "The Google project does not permit the Gemini API. Check the key's API restrictions and whether the Generative Language API is enabled."
        if status == 401:
            return "Gemini authentication failed (401). Re-enter the full secret key through Start Gemini Demo.command."
        if status == 403:
            return "Gemini access denied (403). Check the key's project permissions and API restrictions in Google AI Studio."
        if status == 400:
            return "Gemini rejected this request (400). The key or request configuration needs checking. Restart the updated Gemini launcher for a separate key and model-access check."
        if status == 429:
            return "Gemini usage or rate limit reached. Check your free-tier quota in Google AI Studio and wait before retrying. No sample response was substituted."
        if status == 404:
            return "The Gemini model is unavailable. Check GEMINI_MODEL and model access in Google AI Studio."
    status = getattr(exc, "status_code", None)
    code = getattr(exc, "code", None)
    kind = getattr(exc, "type", None)
    if status == 401:
        return "Authentication failed (401). Restart the demo and paste the full secret API key, not its name or tracking ID. The key may also be expired or revoked."
    if code == "credit_balance_exhausted":
        return "API credits are exhausted (429). Check your OpenAI Platform billing page before retrying."
    if code in {"project_spend_limit_exceeded", "organization_spend_limit_exceeded", "organization_usage_limit_exceeded"}:
        return "An API spending or usage limit was reached (429). Check your OpenAI Platform project and organization limits."
    if code == "insufficient_quota" or kind == "insufficient_quota":
        return "API quota is unavailable (429). Check billing, available credits, and usage limits in OpenAI Platform before retrying."
    if status == 429:
        return "The API rate limit was reached (429). Wait briefly before submitting again."
    if status == 403:
        return "API access was denied (403). Check the key's permissions and your project's model access."
    if status == 404:
        return "The requested model was not found or is unavailable to this project (404). Check OPENAI_MODEL and your project's model access."
    if isinstance(exc, APITimeoutError):
        return "The API request timed out. Check your internet connection and try again."
    if isinstance(exc, APIConnectionError):
        return "Could not connect to the API. Check your internet connection, VPN/proxy, and TLS certificates."
    if status and status >= 500:
        return "The API service encountered a temporary error. Try again shortly."
    if status == 400:
        return "The API rejected the request format (400). The model configuration needs checking."
    return "The API request failed for an unclassified reason. No credentials were displayed."


def load_prompt():
    # Preserve every character, including original newline sequences.
    with (BASE_DIR / "system_prompt.txt").open(encoding="utf-8", newline="") as f:
        return f.read()


def api_provider():
    provider = os.environ.get("AI_PROVIDER", "openai").lower()
    if provider not in ("openai", "gemini"):
        raise ValueError("AI_PROVIDER must be openai or gemini.")
    return provider


def configured_model():
    if api_provider() == "gemini":
        return os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
    return os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")


def api_key_ready():
    variable = "GEMINI_API_KEY" if api_provider() == "gemini" else "OPENAI_API_KEY"
    return bool(os.environ.get(variable)) and not app.config.get("CLASSROOM_DEMO")


def make_client():
    if app.config.get("CLASSROOM_DEMO"):
        raise ValueError("This classroom demo uses scripted samples. Use a live demo launcher for live AI.")
    if not api_key_ready():
        variable = "GEMINI_API_KEY" if api_provider() == "gemini" else "OPENAI_API_KEY"
        raise ValueError(f"Set the {variable} environment variable through the live demo launcher before submitting.")
    if api_provider() == "gemini":
        return OpenAI(api_key=os.environ["GEMINI_API_KEY"],
                      base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                      timeout=60.0, max_retries=1)
    return OpenAI(timeout=60.0, max_retries=1)


def ask_model(client, prompt, question):
    completion = client.chat.completions.create(
        model=configured_model(),
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": question},
        ],
    )
    content = completion.choices[0].message.content
    if content is None:
        raise ValueError("The API returned no text response.")
    return content


def parse_fields(text):
    lines = text.splitlines()
    if len(lines) != 5:
        raise ValueError("Expected exactly five labeled response lines.")
    values = {}
    for label, line in zip(FIELDS, lines):
        match = re.fullmatch(rf"{label}:\s*(.*)", line)
        if not match:
            raise ValueError(f"Expected the {label}: line in the response.")
        values[label.lower()] = match.group(1).strip()
    if values["action"] not in COLORS:
        raise ValueError("The response has an unrecognized Action value.")
    return values


def response_parts(text):
    parts = []
    for line in text.splitlines(keepends=True):
        match = re.fullmatch(r"Action:\s*(ANSWER|CLARIFY|ESCALATE)\s*", line)
        parts.append((line, COLORS[match.group(1)] if match else ""))
    return parts


def run_test_set():
    prompt = load_prompt()
    with (BASE_DIR / "questions.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "question" not in reader.fieldnames:
            raise ValueError("questions.csv must have a column named question.")
        cases = list(reader)
    if not cases or any(not (row.get("question") or "").strip() for row in cases):
        raise ValueError("questions.csv must contain nonempty questions in every row.")
    questions = [question_with_context(row["question"], (row.get("appointment_type") or "").strip())
                 for row in cases]
    failures = []
    rows = []
    with make_client() as client:
        for number, question in enumerate(questions, 1):
            try:
                fields = parse_fields(ask_model(client, prompt, question))
                rows.append({"question": question, **{k: fields[k] for k in
                            ("topic", "sensitivity", "action", "source")}})
            except (OpenAIError, ValueError):
                # Keep a row for every question and continue after individual failures.
                rows.append({"question": question})
                failures.append(number)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=BASE_DIR, delete=False) as f:
            temporary = Path(f.name)
            writer = csv.DictWriter(f, fieldnames=["question", "topic", "sensitivity", "action", "source"])
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(BASE_DIR / "results.csv")
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    message = f"Wrote {len(rows)} questions to results.csv."
    if failures:
        message += " API or response-format failures in question rows: " + ", ".join(map(str, failures)) + ". Their result fields are blank."
    return message


@app.route("/", methods=["GET", "POST"])
def index():
    question = request.form.get("question", "")
    appointment_type = request.form.get("appointment_type", "")
    response = None
    error = None
    notice = None
    if request.method == "POST":
        try:
            if request.form.get("operation") == "test":
                if not batch_lock.acquire(blocking=False):
                    raise ValueError("A test set is already running. Please wait for it to finish.")
                try:
                    notice = run_test_set()
                finally:
                    batch_lock.release()
            else:
                if not question.strip():
                    raise ValueError("Enter an employee question.")
                user_message = question_with_context(question, appointment_type)
                prompt = load_prompt()
                with make_client() as client:
                    response = ask_model(client, prompt, user_message)
                try:
                    parse_fields(response)
                except ValueError:
                    notice = "The model did not return the expected five-line format. Its original response is shown below unchanged."
        except FileNotFoundError as exc:
            error = f"Missing {Path(exc.filename).name}. Place it beside app.py."
        except (ValueError, UnicodeError) as exc:
            error = str(exc)
        except OpenAIError as exc:
            error = api_error_message(exc)
        except (OSError, csv.Error):
            error = "Could not read or write the CSV or prompt file. Check the file format and permissions."
    return render_template("index.html", question=question, error=error, notice=notice,
                           appointment_type=appointment_type, appointment_types=APPOINTMENT_TYPES,
                           response=response, parts=response_parts(response) if response is not None else [])


import sys
from portal import initialize
initialize(app, sys.modules[__name__])

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
