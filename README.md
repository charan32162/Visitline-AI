# Visitline · Repair visit confirmation

**Pasupuleti Charanraj** · Shramii AI/ML internship assignment

This is a text simulation of ten outbound calls for tomorrow in India. The three technicians share four two-hour windows. Four customers have pre-authorized specific waiting-list times. All records and prices are invented. No phone numbers or actual calls are involved.

**Start with the saved run.** Open [the replay](docs/replay.html) in a browser and use the arrows. Inspect [the run and database readback](docs/demo.json), [test outcomes](docs/results.md), [agent flow](docs/flow.pdf), [one-page integration design](docs/integration.pdf) and [ten Hindi/English examples](samples.jsonl). The replay is a fixed view of the recorded run. Rerunning the CLI writes a new run.json.

## Guided recording on Windows

1. Extract the ZIP. Start Docker Desktop with Linux containers and install Python 3.12 or 3.13 if needed.
2. Double-click **setup.cmd**. It creates a local environment, installs packages, regenerates two local English traces, starts both demo databases and runs all 28 tests. Allow time for the first download.
3. Double-click **record.cmd** and maximize the terminal. The window waits for you on screen 1. This launcher runs the app. Use your own screen recorder to capture it.
4. Press Enter. On screen 2 type **1** and press Enter. Press Enter once for the suggested reply and once for the inspection question. On screens 3 through 7 press Enter once per screen. Screen 8 runs pytest. Wait for the result and stop recording before closing.
5. If Docker is unavailable, **practice.cmd** rehearses the same flow using previously saved database results and skips three integration tests. Only record.cmd queries both databases. Both launchers run the deterministic baseline and compare Raj’s result with the stored local model run. They use no model API key.

The command-line equivalents are `python demo.py` and `python demo.py --practice`. Both display the English fixture. Hindi remains supported in the parser, FAQ, automated checks and bilingual training data. The saved replay uses the model run, with a separate keyboard-controlled view.

**Hosted traces** are optional for rehearsal. For submission use the LangSmith steps below. If you omit the key from .env, an interactive terminal asks for it privately only when you request an upload. Never show the key or the .env file while recording.

## Run on Windows

Use Python 3.12, UTF-8 and PowerShell in the project folder. Docker Desktop is needed only for the database steps below. The first run uses a reproducible rules baseline with LangGraph, LangChain prompts and validation. No API key is needed.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
python -m pytest -q
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` in place of `python`. On Linux or macOS create the environment with `python3.12 -m venv .venv` and run `source .venv/bin/activate`. Keep the terminal in UTF-8 for Hindi.

Try `python main.py --play 5`. Press 3, type “Washer leaks, near City Mall, 4 pm” and press Enter for no question. Asha takes the visit at 16:00. Vijay can take the freed 11:00 slot. The other nine inputs remain scripted. Use commas between the problem, landmark and explicit start time for best results with the baseline. Empty keypad input simulates no answer.

## Exercise PostgreSQL and MongoDB

Use dedicated demo databases. Compose binds to localhost with disposable development credentials. A run replaces this mock day’s schedule, preserves opt-outs and appends call history under a fresh run ID. Never point this demo at a production database.

```powershell
docker compose up -d --wait
python main.py --db
$env:DB_TESTS = "1"
python -m pytest -q
docker compose exec postgres psql -U demo -d visits -c "\d visitline.schedule"
Get-Content db/schedule.sql | docker compose exec -T postgres psql -U demo -d visits
docker compose exec mongo mongosh visitline --quiet --eval 'db.audit.findOne({"call.id":10})'
Get-Content db/humans.js | docker compose exec -T mongo mongosh --quiet
docker compose stop
```

On a POSIX shell use `export DB_TESTS=1` and `cat` for Get-Content. Set PG_DSN and MONGO_URI in a private .env if using other local ports. The defaults are in [.env.example](.env.example). The CLI prints the dispatch query result and the current run’s handoff IDs. The Mongo shell query returns historical handoffs across runs. Add a run filter to isolate one attempt.

### Why two databases?

- **PostgreSQL** owns customers, consent, visits, technicians, queue position, raw call responses and the current schedule. Foreign keys preserve identity. A transaction and advisory lock serialize demo schedule replacement. The primary key (day, tech, hour) protects held and ready slots. UNIQUE(day, customer) also prevents duplicate appointments. Fixed, non-overlapping windows make equality sufficient. Variable durations would need interval conflict checks.
- **MongoDB** holds one audit document per run and customer. A no-answer transcript, a multilingual reply with extracted JSON and a handoff ticket have different shapes. A waiting-list decision has its own document. All share the run ID and customer identity.
- **Recovery** · The SQL transaction also stages the documents in audit_outbox. MongoDB upserts by a stable ID and the worker deletes delivered entries. After an outage, restore MongoDB and run `python main.py --flush`. Pending writes are safe to replay. A database failure before SQL commit leaves the prior schedule intact. A local run.json is written before saving.

See [DDL](db/schema.sql), [tomorrow by technician](db/schedule.sql) and [human queue](db/humans.js).

## Run a model

The saved demo used local Qwen2.5-0.5B-Instruct Q4_K_M, llama-cpp-python 0.3.16, PostgreSQL 16.2 and MongoDB 7.0.14. The weights are separate. The optional CPU runtime may require a C++ toolchain and CMake. On Windows the hosted option is simpler if you already have a key.

**Local model** · Start the databases again if stopped. Download the [Qwen GGUF weights](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf) into the project as model.gguf. The tested file has SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.

```powershell
python -m pip install llama-cpp-python==0.3.16
docker compose up -d --wait
python main.py --gguf model.gguf --db
```

**Hosted model** · Copy .env.example to .env and set OPENAI_API_KEY with a model supporting strict JSON schema. Run `python main.py --live --db`. This sends the mock language inputs to that provider and may incur charges. It was not exercised for the recorded demo. Invalid responses or timeouts produce a review ticket. Omit --db in either mode for file-only output.

## How the graph decides

1. **Calling** reads the keypad and logs the menu, response and acknowledgement. A 1 or 3 routes to details. Other inputs route to decision.
2. **Details** collects the problem, landmark and preferred time. LangChain wraps a chat prompt, model and Pydantic parser. In local mode the grammar restricts phrase choices to input chunks. Lexical checks handle unsupported or swapped phrases, explicit hours and control flags. Hosted mode uses structured model output with additional evidence checks. The baseline uses a rules runnable. The model cannot write bookings.
3. **FAQ retrieval** compares normalized token sets with the bilingual [FAQ and price list](faq.json). A source must meet a Jaccard threshold of 0.8 and cover all query terms. The model selects a source or abstains. The reply quotes the matching paragraph verbatim. With no match the agent admits uncertainty and routes to a person. The baseline uses deterministic source selection. This small, conservative retrieval method will miss some paraphrases.
4. **Decision and handoff** give risk and contact preferences priority. Missing facts, a conflict or an unsupported question produce an open ticket. The graph ends at the human queue. It never simulates an operator approving a case. The simulation replays fixtures, including past opt-out events. It does not dial or run a retry campaign.
5. **Batch scheduling** reserves every original booking before the first call. A move needs a free technician. Unclear cases hold capacity and cannot dispatch. A cancellation or an explicit absence releases the slot. Absence also requires a new-date ticket. After all calls, fill only released windows by queue rank and pre-approved time, with technician order as a tie-breaker. The planner is greedy and does not optimize route distance or revisit earlier failed moves.

## LangSmith

[Success](docs/english-confirmation.json) and [controlled failure](docs/missing-reservation.json) are local LangSmith SDK run-tree exports with timestamps, child runs and shortened errors. These repeatable traces use the baseline. The failed trace deliberately removes the booking from the snapshot so the decision node raises before dispatch. A normal handoff is a successful graph execution.

```powershell
python traces.py
```

For hosted runs, add LANGSMITH_API_KEY and the desired LANGSMITH_PROJECT to .env. Run `python traces.py --upload` for project links. To make **two new mock runs public**, use `python traces.py --upload --public` instead, only if public sharing is intended and permitted in your workspace. Review the printed links in a signed-out window. The project contains no hosted URLs or credentials.

## Scope and files

The text interface has one details turn and one optional question. Hindi and English support is limited by phrasing, especially in rules mode. No speech recognition, live telephony, human operator UI, external booking API or model training is included. The integration PDF describes the proposed production boundary. Tests use deterministic language processing so they need no paid service. Three database tests skip unless DB_TESTS=1.

Read [agent.py](agent.py) for state and routing, [language.py](language.py) and [local_model.py](local_model.py) for extraction and FAQ handling, [fixtures.py](fixtures.py) for synthetic data, [storage.py](storage.py) for persistence and [traces.py](traces.py) for trace capture.
