# PolicyDesk
**An AI HR Policy Assistant with Question Triage and Human Escalation**

Zachary Hoffman, Damir Subkhankulov and Farhad Farzam

[Presentation slides](PolicyDesk-Presentation.pptx) · [Technical Q&A](#technical-questions-from-the-presentation) · [Reflection](REFLECTION.md) · [Evaluation](#evaluation)

**[Watch the final presentation](Group-3-Final-Presentation.mp4)** (MP4, 12:51). The recording shows PolicyDesk in use at 4:10. If your browser shows a file page, select **Download raw file** to watch it locally.

## The problem

Two employees ask how much annual leave they earn each month. One has a temporary appointment and the other a fixed-term appointment. The same question can require different policy provisions. Employees spend time looking for the right answer, and HR generalists repeat the lookup. A confident mistake can affect an employee’s plans. A complaint about retaliation needs a different kind of response altogether.

Our presentation models 100 inquiries per month costing $500 in employee time and $1,000 in HR time. That totals $1,500 per month or $18,000 annually. These are hypothetical costs. We have not measured savings.

## How it works

PolicyDesk uses Python and Flask to collect a question and optional appointment type. It shows the topic, sensitivity, action, response and source. Employees can review the evidence, supply missing information or submit an escalation to a local review queue. No message is sent to an HR department.

The default classroom mode uses phrase patterns, appointment rules and calendar checks. For supported questions it can look up a specific provision directly. A separate BM25-style keyword search ranks policy passages for the evidence panel. It uses word aliases and an appointment adjustment. It has no embedding model or vector database.

In optional **Live AI** mode, the app calls an external language model through the OpenAI Python SDK. The **Retrieved policy** strategy supplies up to six ranked passages. **Original full prompt** supplies the entire original file unchanged. **No-handbook baseline** supplies no policy evidence. The workspace checks response format and whether cited references exist. A valid reference alone cannot establish that the answer is correct.

## Technical questions from the presentation

### 1. How did we use Flask, and which libraries did we use with it?

We used **Flask as our Python web framework**. When an employee submits a question, the Flask route in [portal.py](portal.py) reads the question and appointment type from the form. It calls the offline rules or the selected live model, saves the interaction in SQLite, and renders the result using [the workspace template](templates/portal.html).

Our [requirements file](requirements.txt) lists Flask and the OpenAI Python SDK. The SDK connects to OpenAI or Google Gemini in live mode. The classroom demo runs locally without an API call. We also used Python’s built-in libraries, including `sqlite3` for storage, `re` for phrase matching, and `collections.Counter` and `math` for ranking policy passages.

### 2. Did we use vector embeddings to remember follow-up questions?

**No. We used Flask sessions and SQLite for conversational memory.** The Flask session holds the ID of the latest interaction. When the employee selects **Include earlier messages**, the server checks that ID and loads the conversation from SQLite. Each conversation supports up to ten turns.

For example, an employee asks “How much annual leave do I earn each month?” without selecting an appointment type. PolicyDesk asks for the missing detail. When the employee replies “Temporary appointment,” the offline rules apply that detail to the earlier question and select the temporary appointment provision. The employee can answer without repeating the question.

In offline mode, [the context helper](conversation_context.py) combines employee messages using text patterns, so it can miss unfamiliar phrasing. In live mode, [the workspace](portal.py) sends the earlier questions and responses with the current message to the model.

Policy search is separate from memory. [The search code](policy_index.py) uses BM25-style scoring to rank passages by matching words and predefined aliases. It uses neither an embedding model nor a vector database.

## Run the classroom demo

Use Python 3.10 or later. From the repository root on macOS or Linux, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python classroom_demo.py
```

On Windows PowerShell, run

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe classroom_demo.py
```

Open [the local workspace](http://127.0.0.1:5052/workspace/) while the server runs. No API key is needed. Press Ctrl+C in the terminal to stop.

| Try a scenario | What to observe |
|---|---|
| Annual leave | Select a temporary appointment and request guidance. Start a new conversation and repeat with a fixed-term appointment. Compare the ANSWER citations. |
| Parental leave | Ask about next spring. After CLARIFY, keep **Include earlier messages** checked and reply “Birth date January 1, 2026. Start March 1, 2026. End March 28, 2026.” Inspect the calendar check. It does not approve leave. |
| Workplace concern | Submit the sample concern. After ESCALATE, submit the case to the local HR review queue and inspect its status. |

Use synthetic questions only. The app stores questions, follow-ups, cases and evaluation records in local SQLite storage under `data/`. Starting a new conversation does not erase records. This prototype lacks production access controls.

### Optional live use

From the activated environment run either `python launch_demo.py` for [OpenAI](http://127.0.0.1:5050/workspace/) or `python launch_gemini.py` for [Gemini](http://127.0.0.1:5053/workspace/). Enter your own key at the hidden prompt. The launchers also accept OPENAI_API_KEY or GEMINI_API_KEY from the environment. Never put a key in a project file.

Select **Live AI**, choose the strategy under **Model strategy**, and submit one synthetic question. Model defaults are `gpt-4.1-mini` and `gemini-3.1-flash-lite`, configurable with OPENAI_MODEL and GEMINI_MODEL. Provider access and quota are required. Requests can incur charges and send question history, appointment context and selected prompt content to the provider.

## Data

The team supplied a UN policy excerpt in [system_prompt.txt](system_prompt.txt). The exact edition and original download URL remain unverified. The official UN links below are reference points for verification.

[questions.csv](questions.csv) contains **60 synthetic cases** with draft labels pending HR review. The initial 12 cases grew to 60 after feedback. We added appointment context and [one paraphrase per case](tests/offline_paraphrases.json), paired by row order. Expected actions comprise 32 ANSWER, 9 CLARIFY and 19 ESCALATE. All 60 cases informed development, including the 18 marked holdout. None qualifies as an independent test set.

## Evaluation

Run these commands from the repository root with the virtual environment active.

```sh
python -m unittest discover -s tests
python evaluate_offline.py
```

**50 software tests passed.** The suite includes the paired regression checks below. These checks compare four fields with draft labels. They do not grade the substance of the response.

| Offline measure | Original questions | Paraphrases |
|---|---:|---:|
| Topic, sensitivity, action and source all match | 60/60 | 60/60 |
| First passage includes every expected citation | 26/32 | 12/32 |
| First six passages include every expected citation | 31/32 | 26/32 |

The retrieval comparison uses only the 32 cases with expected citations. A single passage cannot cover a multi-citation label. Increasing the limit to six helped, but the paraphrases still lost five cases compared with the originals. Case 17 illustrates why the scores differ. The offline rule selects the expected authorization reference directly even though the search misses it in its first six passages.

**Live model accuracy remains unmeasured.** API access blocked a completed benchmark. With a working provider, open Evaluation and compare the no-handbook baseline, full prompt and retrieval on the same questions. Inspect errors, source matches, missed and unnecessary escalations, retrieval recall and latency. Have HR reviewers grade answer correctness on fresh unseen cases before making performance claims.

## AI use and sources

We used ChatGPT and Codex to help design and implement the Flask workflow, expand synthetic examples, write tests, troubleshoot follow-ups and prepare presentation and repository materials. We checked the generated logic against the draft labels and tested retrieval separately. Human policy validation remains outstanding. OpenAI and Gemini are optional runtime integrations.

- [United Nations Staff Rules](https://policy.un.org/en/human-resources/general-provisions/staff-rules) and [UN parental and family leave](https://policy.un.org/en/human-resources/health-benefits/parental-leave-and-family-leave) provide official policy references.
- [Synthetic case expansion](scripts/expand_dataset.py) documents the additional cases. The team supplied the original 12 questions. The data contains no employee records.
- [Flask documentation](https://flask.palletsprojects.com/en/stable/), [Python SQLite](https://docs.python.org/3/library/sqlite3.html), [OpenAI Chat Completions](https://developers.openai.com/api/reference/python/resources/chat/subresources/completions/methods/create) and [Gemini compatibility documentation](https://ai.google.dev/gemini-api/docs/openai) cover the application dependencies and API interfaces.
- [Local retrieval implementation](policy_index.py) and [offline routing rules](offline_guidance.py) show how the classroom results are produced.
