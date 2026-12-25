# Text-to-SQL Agent (LangGraph)

A small, standalone Python project that answers plain-language questions about a seeded PostgreSQL advertising database. The graph selects schema, generates SQL, validates it, runs it read-only, retries validation/database failures, and formats the returned rows.

## What is included

- Five LangGraph nodes: schema selector, SQL generator, validator, executor, and formatter. The selector can ask one clarification question when a required choice is missing.
- SQLGlot validation for one read-only `SELECT`, public-schema table allowlisting, and an enforced row limit.
- A PostgreSQL `agent_reader` role with no write privileges, read-only transactions, and a statement timeout.
- A deterministic seed database with advertisers, campaigns, users, and 12,000 impression rows.
- A 30-question benchmark, five write-intent safety prompts, and three comparison variants.
- JSON Lines attempt logs containing each attempt's question, SQL, error, and stage. Logs are local and ignored by Git.
- Additional checks reject `SELECT INTO`, row-locking queries, and selected functions that can cause side effects or bypass the timeout.

## Windows quick start

Run these commands from the project folder in PowerShell.

```powershell
python -m venv .venv
```

Creates an isolated Python environment for the project.

```powershell
.\.venv\Scripts\Activate.ps1
```

Activates the environment in the current PowerShell window.

```powershell
Copy-Item .env.example .env
```

Creates local settings. Put either an OpenAI key or a Groq key in `.env`.

```powershell
python -m pip install --upgrade pip
python -m pip install -e .
```

Installs the CLI, LangGraph, SQLGlot, Psycopg, and the supported model integrations.

```powershell
docker compose up --build -d db
```

Builds and starts PostgreSQL. On the first start, Docker creates the sample tables, rows, read-only role, and grants.

```powershell
python -m text_to_sql "How many campaigns are currently active?"
```

Runs one question and prints the answer, SQL used, and returned rows. Running `python -m text_to_sql` without a question starts an interactive prompt; each prompt is independent and there is no conversation memory.

## Model configuration

The default provider is OpenAI. Add a valid key and model in `.env`:

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=your_key_here
```

Or use Groq:

```dotenv
LLM_PROVIDER=groq
LLM_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=your_key_here
```

The SQL generator uses temperature 0. The same model formats answers and selects schema in the full graph.

## Run the benchmark

```powershell
python -m text_to_sql.evaluation
```

Runs all 30 questions against the generator-only baseline, retry-only graph, and full graph, then reports result-set execution accuracy by difficulty, average attempts, and failure categories such as wrong join, wrong filter, invalid SQL, database error, and ambiguity. Expected SQL is executed using the same read-only database role.

```powershell
python -m text_to_sql.evaluation --limit 3 --variants full --json reports\latest.json
```

Runs a smaller diagnostic sample and writes its report to the requested JSON file. Do not use a partial run as the benchmark result in project claims.

Execution accuracy compares returned row values as an unordered multiset, so equivalent SQL does not need to match the expected SQL text. Row column order still needs to match the expected projection. The safety report checks the five explicit write requests before query execution and checks representative unsafe SQL payloads against the validator.

## Graph variants

| Variant | Schema selector | Maximum SQL attempts |
| --- | --- | ---: |
| `baseline` | All tables | 1 |
| `retry_only` | All tables | `MAX_ATTEMPTS` (default 3) |
| `full` | LLM-selected tables | `MAX_ATTEMPTS` (default 3) |

Every variant still uses SQL validation and the read-only executor. Each validation or database failure is fed back with its failing SQL on the next generation attempt. The attempt cap counts the initial generation as attempt one.

## Main settings

| Setting | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `openai` | `openai` or `groq` |
| `LLM_MODEL` | `gpt-4o-mini` | Model name for the selected provider |
| `DATABASE_URL` | local `agent_reader` URL | Must connect as `agent_reader` |
| `DATABASE_STATEMENT_TIMEOUT_MS` | `5000` | Per-query server timeout |
| `MAX_ROWS` | `100` | Maximum rows allowed by generated SQL |
| `MAX_ATTEMPTS` | `3` | Initial generation plus retries |
| `ATTEMPT_LOG` | `logs/attempts.jsonl` | Local per-attempt log |

The app rejects a `DATABASE_URL` whose username is not `agent_reader`. PostgreSQL is published on host port `5433` because port `5432` is already in use on this machine. The sample passwords are for local development; update `POSTGRES_ADMIN_PASSWORD`, `AGENT_DB_PASSWORD`, and the password in `DATABASE_URL` together before exposing the database beyond localhost.

## Project layout

```text
benchmark/             30 benchmark questions and safety prompts
db/                    PostgreSQL image and initialization scripts
schema/schema.txt      Compact schema description for the graph
src/text_to_sql/       Graph, validator, executor, CLI, and evaluator
```

