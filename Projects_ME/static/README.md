# Local Desktop Assistant

A private, local-first assistant that runs on your own computer:
- your tasks, calendar and notes;
- your documents (search and answers with citations);
- your meetings (summaries, owners, deadlines);
- presentations and email **drafts** (it never sends email);
- workflows you define;
- several assistants coordinated behind one entry point.

**Everything stays on your machine.** The database is one SQLite file, and the API listens on `127.0.0.1` only. The single exception is the model calls you configure: text goes to Anthropic with your own API key, after personal details have been replaced by placeholders. There is no telemetry, no cloud database, and no account.

> Status: all ten milestones are implemented. What is verified, and how, is in [docs/MILESTONE_STATUS.md](docs/MILESTONE_STATUS.md). Model-quality results need a real key; see [docs/EVALUATION.md](docs/EVALUATION.md).

## Install

Requirements: Python 3.12 or 3.13, Windows, macOS or Linux. [uv](https://docs.astral.sh/uv/) is recommended; plain `pip` also works.

```bash
git clone <this repository> local-desktop-assistant
cd local-desktop-assistant
uv venv --python 3.12
uv pip sync requirements.lock          # the exact tested versions
uv pip install -e . --no-deps          # the assistant itself (the `lda` command)
# or: pip install -e ".[dev]"
```

A wheel works too: `uv build --wheel`, then `pip install dist/local_desktop_assistant-*.whl`.

## First run

```bash
lda init -w "C:/Users/me/Documents/Assistant"   # data directory, config.yaml, database
lda token generate                              # prints a local API token
```

Create a `.env` file next to where you start the assistant. Copy `.env.example` to `.env` and fill it in:

```
LDA_API_TOKEN=<the token from lda token generate>
ANTHROPIC_API_KEY=<your Anthropic key>          # optional: only model-backed features need it
```

`.env` is git-ignored. **Put real values only in `.env`, never in `.env.example`**, which is a template that gets committed.

```bash
lda health          # checks config, database, schema, disk, keys
lda serve           # starts the API on http://127.0.0.1:8765 (Ctrl+C, or `lda stop` from another terminal)
```

Then call the API with your token, for example:

```bash
curl -H "Authorization: Bearer $LDA_API_TOKEN" http://127.0.0.1:8765/v1/ask \
     -H "Content-Type: application/json" -d '{"message": "what is on my calendar tomorrow?"}'
```

The full API reference is at `http://127.0.0.1:8765/docs` while the server runs, and in [docs/API.md](docs/API.md).

## Everyday commands

| What | Command |
|---|---|
| Start, stop, check | `lda serve`, `lda stop`, `lda health` |
| Background work without the API | `lda worker` (or `lda worker --once`) |
| Settings | `lda config show`, `lda config validate`, `lda config set PATH VALUE` |
| Database | `lda db upgrade`, `lda db current`, `lda db backup`, `lda db restore FILE` |
| Jobs and runs | `lda jobs list`, `lda jobs show ID`, `lda runs list`, `lda runs show ID` |
| Your data | `lda data export`, `lda data erase TYPE ID`, `lda data erase-all --yes` |
| Safety | `lda policy show`, `lda policy validate`, `lda audit verify` |
| Documents | `lda knowledge index WORKSPACE [FOLDER]`, `lda knowledge search "..."` |
| Workflows | `lda workflows import FILE`, `simulate NAME`, `approve NAME --version N`, `run NAME` |
| Custom tools | `lda tools list`, `lda tools trust plugin_NAME` |
| Costs | `lda costs report`, `lda costs forecast`, `lda costs what-if --budget 10` |
| Quality | `lda eval llm`, `lda eval gate BASE CAND`, `lda eval synth --workflow NAME --run` |
| Crash reports (local) | `lda crash list`, `lda crash show ID` |

Run `lda --help` or `lda COMMAND --help` for details.

## Documentation

Start with **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**: how the parts fit together, and where to find each one in the code.

| Topic | Document |
|---|---|
| Running it day to day: backup, restore, upgrades, troubleshooting | [OPERATIONS.md](docs/OPERATIONS.md) |
| Settings | [CONFIGURATION.md](docs/CONFIGURATION.md) |
| HTTP API | [API.md](docs/API.md) |
| Data model, retention, durability | [DATA_MODEL.md](docs/DATA_MODEL.md) |
| Jobs, schedules, streaming | [JOBS.md](docs/JOBS.md) |
| Model gateway, retries, costs | [LLM.md](docs/LLM.md) |
| Assistants and approvals | [AGENTS.md](docs/AGENTS.md) |
| Supervisor, custom assistants, plugins, MCP | [ORCHESTRATION.md](docs/ORCHESTRATION.md) |
| Documents and retrieval | [RETRIEVAL.md](docs/RETRIEVAL.md) |
| Meeting, presentation, email graphs | [GRAPHS.md](docs/GRAPHS.md) |
| Long-term memory | [MEMORY.md](docs/MEMORY.md) |
| Workflows | [WORKFLOWS.md](docs/WORKFLOWS.md) |
| Calendar details | [CALENDAR.md](docs/CALENDAR.md) |
| Evaluation and the release gate | [EVALUATION.md](docs/EVALUATION.md) |
| Failure recovery targets | [RECOVERY.md](docs/RECOVERY.md) |
| Security review, threat model, privacy | [SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md), [THREAT_MODEL.md](docs/THREAT_MODEL.md), [DATA_PRIVACY.md](docs/DATA_PRIVACY.md) |
| Consolidated security findings, dependencies | [SECURITY_FINDINGS.md](docs/SECURITY_FINDINGS.md), [DEPENDENCIES.md](docs/DEPENDENCIES.md) |
| Decisions and their reasons | [ASSUMPTIONS_AND_DECISIONS.md](docs/ASSUMPTIONS_AND_DECISIONS.md) |
| Progress and evidence | [MILESTONE_STATUS.md](docs/MILESTONE_STATUS.md) |

## Development

```bash
uv pip sync requirements.lock && uv pip install -e . --no-deps
ruff check src tests          # lint
mypy src                      # types
pytest                        # all tests (scripted model; no key or network needed)
pytest --cov                  # with coverage (minimum enforced in pyproject.toml)
pytest -m "not slow"          # skip process-kill and server tests
python scripts/secret_scan.py # no secrets in files that would be committed
python scripts/dependency_report.py   # writes docs/DEPENDENCIES.md
```

CI runs all of these on every push (`.github/workflows/ci.yml`). The tests never use a real API key or the network, and never read your data: every test gets its own temporary data directory.
