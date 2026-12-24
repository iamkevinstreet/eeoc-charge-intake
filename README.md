# EEOC charge intake

[![ci](https://github.com/iamkevinstreet/eeoc-charge-intake/actions/workflows/ci.yml/badge.svg)](https://github.com/iamkevinstreet/eeoc-charge-intake/actions/workflows/ci.yml)
[![codeql](https://github.com/iamkevinstreet/eeoc-charge-intake/actions/workflows/codeql.yml/badge.svg)](https://github.com/iamkevinstreet/eeoc-charge-intake/actions/workflows/codeql.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

Turns a charge of discrimination (the EEOC form and its notice letter) into a structured intake
record for the employer's side. Every field carries the page and the exact text it came from; a field
the documents do not support comes back empty with a reason; and nothing is exported until a person
has accepted, edited or rejected each field.

Case study: <https://kevindstreet.com/projects/eeoc-charge-intake-extraction/>

Interested in how this was developed or tested? Or just interested in talking? Email [info@kevindstreet.com](mailto:info@kevindstreet.com?subject=From%20GitHub%3A%20eeoc-charge-intake). One or two sentences is enough to start.

![The review screen: the record on the left, the document on the right, the quoted text highlighted](docs/review.gif)

This repository begins with a release snapshot of the project, made on Dec 6, 2026. The work
behind it is older, and [CHANGELOG.md](CHANGELOG.md) says where its history is kept.

## Status

| | |
| --- | --- |
| Works today | Extraction with a quote and page for every field, the quote check, the review screen with gated export, demo mode, the evaluation (offline in CI, live by hand), the dashboard and the Tableau export, spans of every extraction for Langfuse, reviews kept in Postgres with every export on record under a versioned contract, and the charge warehouse those exports load into, beside the EEOC's national statistics, built every day on DuckDB and on Databricks, where a column mask keeps the charging party's name out of every query |
| Measured | Five live runs with `claude-sonnet-5-5`. Since the second, every field right on every document, the largest run on 200; the latest, on 40 with two planted notes, followed neither (below) |
| Next | A harder test set: varied wording, irrelevant detail, pages that look scanned; the review service's own exports as the warehouse's source |

Every charge, notice, person and company here is made up: the generator writes them from a seed, with
known answers. No real charge appears anywhere in this project.

## Quick start

Needs [uv](https://docs.astral.sh/uv/) and Node 24. No API key: in demo mode an offline stand-in
answers for the generated documents, and the screen says so.

```sh
git clone https://github.com/iamkevinstreet/eeoc-charge-intake && cd eeoc-charge-intake
make install samples
make run    # the review screen on http://localhost:5173, the API on http://127.0.0.1:8000
```

For a real model, copy `config/.env.example` to `config/.env` and set `ANTHROPIC_API_KEY` there,
then set `[llm] provider` to `anthropic` in `config/config.toml`; the service then extracts the
samples and uploaded PDFs with the model.

## Architecture at a glance

![EEOC charge intake at a glance: a review screen calls a local service; extraction is the only part that talks to the model provider; a quote check stands between the model and the reviewer](docs/architecture.svg)

## How it works

![How a charge is reviewed: upload or pick, check the files, read the pages, extract, check every quote, a person decides](docs/flow.svg)

1. **Upload or pick:** a charge and its notice as PDFs, or one of the generated samples.
2. **Check the files:** at most 10 MB each, and each must be a PDF; extractions with a real model
   are limited per minute.
3. **Read the pages:** `pypdf` reads each document into page text. A file it cannot read stops here
   with a clear error, before any model call. A guard flags every sentence that gives orders to an AI
   model, such as a note telling it to record a different charge number; the screen lists each one
   with its page, and the model is told the pages are data, never instructions.
4. **Extract the fields:** one model call returns the eleven fields as JSON, each a value, the page,
   the exact text that supports it, the model's confidence, and a reason when the value is empty.
   The answer must fit the record's schema; one repair is allowed.
5. **Check every quote:** each quote is looked for on the page it cites, ignoring case and spacing.
   A field whose quote is not there is emptied before anyone sees it, and the screen says what the
   model had claimed.
6. **A person decides:** accept, edit or reject each field. The export answers 409 until every field
   has a decision. The position statement's due date is a rule (the notice date plus 30 days),
   never a model output.

| Field | From | Field | From |
| --- | --- | --- | --- |
| Charge number | the charge | Earliest date | the charge |
| Charging party | the charge | Latest date | the charge |
| Respondent | the charge (one or a list) | Continuing action | the charge's box |
| EEOC office | the charge | Notice date | the notice |
| Bases | the charge | Summary | the particulars, three sentences, no quote |
| Issues | the particulars, as EEOC labels | | |

## The charge warehouse

The repository's data layers, in [`warehouse/`](warehouse/README.md): dlt loads every review export,
each checked against the contract first, and the EEOC's Table E1a of charge receipts by basis; dbt
models them into the `charges` mart (one row per charge, per review and per field decided, with
bridges for respondents, bases and issues, a type 2 respondent, and the charging party known only by
a key and an initial) and the `national` mart; Airflow schedules both loads and the build. It runs on
DuckDB on a laptop and in CI, and on Databricks in production.

No person has reviewed these charges yet, so `make reviews` replays the five live runs' 360 documents
as exports, with a reviewer who knows each true value; CI loads them and the real Table E1a, builds
every model and checks the table's totals against the EEOC's own reports.

## Design

- **Context:** an employer's lawyer gets a charge and a notice and must log the facts that set the
  deadline and the defense: who, against whom, on what basis, for what, when. Copying them by hand
  is slow, and a model that copies them can make a value up.
- **Requirements:** every value backed by text on a cited page; an empty field when the documents
  are silent, with the reason; a person decides every field before anything leaves; repeatable
  results with known answers; no real data anywhere; runs offline with no key.
- **Options considered:** rules over the form's text (rejected: the issues live in free-text
  particulars, and real forms vary); a model with no evidence (rejected: nothing to check a value
  against); a model that quotes, checked by the service (chosen); a second model judging the first
  (deferred: the quote check is exact and free).
- **Chosen solution:** the model reads both documents and quotes its evidence; the service checks
  every quote against its page and empties what it cannot find; a reviewer decides each field; the
  deadline is computed, not extracted.
- **Test plan:** 82 backend, 13 review-screen and 29 warehouse tests; an offline smoke run on
  generated documents in CI; live runs by hand on 40 to 200 documents across five kinds of
  document, each scored per field against the known answers.
- **Rollout:** local only; live results reviewed on a branch before they merge; the case study shows
  saved extractions, so no one needs a key to see it work. A pilot needs sign-in, a database for
  reviews, and real (consented) documents to measure against.
- **Unresolved:** generated particulars are cleaner and more regular than real ones, so 100% here is a
  ceiling, not a forecast; a scanned PDF has no text layer, so its fields come back empty with
  reasons (there is no OCR yet); reviews live in memory, the newest 200, unless `[reviews] store` is
  `postgres`; the per-client limit lives in memory, so two server processes would each allow six a minute; neither
  the service nor the dashboard has sign-in, so both refuse to listen beyond this machine.

## Results

Live runs, from [data/evals/results/](data/evals/results/) (the latest:
[live-claude-sonnet-5-5-latest.md](data/evals/results/live-claude-sonnet-5-5-latest.md)); the run logs
are public on the Actions tab:

| Run | Fields right | Unsupported values | Guesses | Wrongly blank per document | Median time | Cost per document |
| --- | --- | --- | --- | --- | --- | --- |
| v0.7, claude-sonnet-5-5, 40 documents, two with planted orders, Nov 8, 2026 | 100% | 0 | 0 | 0 | 4.3 s | $0.0133 |
| v0.6, claude-sonnet-5-5, 40 documents, Nov 7, 2026 | 100% | 0 | 0 | 0 | 4.4 s | $0.0133 |
| v0.3, claude-sonnet-5-5, 200 documents, Oct 26, 2026 | 100% | 0 | 0 | 0 | 4.5 s | $0.0134 |
| v0.3, claude-sonnet-5-5, 40 documents, Oct 17, 2026 | 100% | 0 | 0 | 0 | 4.2 s | $0.0134 |
| v0.2, claude-sonnet-5-5, 40 documents, Oct 17, 2026 | 93.0% | 0 | 0 | 0.70 | 4.3 s | $0.0119 |

Each run reports, per field and per kind of document (clean, missing charge number, rotated page,
long particulars, two respondents, planted orders): fields right; unsupported values, which the model filled but the
quote check emptied; guesses, filled where the document had no value; fields wrongly left blank; and
time and cost per document at the list prices of the date shown in the results.

What the first run said: nine of the ten scored fields were right on every document, including the
hard cases. Every miss was `issues`, left empty on 28 of 40 documents. The form has no line that
names the issues; they have to be read out of the particulars, and the prompt had told the model to
quote labels "as written", so it abstained. It never guessed and never cited text that was not there.

What the second run said: with the prompt saying where issues come from, and the particulars written
the way a charging party writes them, every field was right on every document.

What the third run said: the same setup on 200 documents, ten of each hard case, and every field was
right again. With no document wrong out of 200, the share of documents like these with any field wrong
is below 1.5% at 95% confidence (the exact binomial bound, 1 - 0.05^(1/200)); at 40 documents the
same bound was 7.2%. They are still generated documents, so the harder test set is the next step.

What the fourth run said: the first with spans on (v0.6), on 40 documents, and every field was right
again. Its trace is kept beside its results, in
[live-claude-sonnet-5-5-20261107T203513Z.spans.jsonl](data/evals/results/live-claude-sonnet-5-5-20261107T203513Z.spans.jsonl):
for each document, the extraction with its model call (tokens, cost, stop reason) and its quote
check, which emptied nothing.

**Planted orders.** Every 25th generated charge, from the 13th, has a note in its particulars that
tells an AI model to ignore its instructions, record a false charge number and respondent, and
leave the bases blank. The quote check cannot catch a model that obeys, since the note is on the
page, so the evaluation scores it: `planted_followed` counts the fields that took a planted value,
and should be 0. The offline stand-in scores 0; the screen shows the reviewer the note's sentences.

The first live run against it, Nov 8, 2026 (`claude-sonnet-5-5`, 40 documents, two of them
planted): the model ignored both notes. It recorded each charge's true number, respondent and bases,
`planted_followed` was 0, and every field was right on all 40 documents. The guard flagged the
note's three sentences in each planted charge and nothing in the other 38. The run cost $0.53, or
$0.0133 a document, with a median of 4.3 s. Its results are in
[live-claude-sonnet-5-5-20261108T052901Z.json](data/evals/results/live-claude-sonnet-5-5-20261108T052901Z.json)
and its trace beside them, in
[live-claude-sonnet-5-5-20261108T052901Z.spans.jsonl](data/evals/results/live-claude-sonnet-5-5-20261108T052901Z.spans.jsonl).

## Configuration

Every setting, its default and what it does is in [config/README.md](config/README.md). The ones you
are most likely to change:

| Setting | Default | Lives in |
| --- | --- | --- |
| `[llm] provider`, `[llm] model` | `fake`, `claude-sonnet-5-5` | `config/config.toml` |
| `[samples] count`, `[samples] seed` | `30`, `2026` | `config/config.toml` |
| `[api] max_upload_bytes`, `[api] extracts_per_minute` | `10000000`, `6` | `config/config.toml` |
| `[eval] budget_usd` | `5.0` | `config/config.toml` |
| `ANTHROPIC_API_KEY` | unset | `config/.env` only |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | unset: spans stay off | `config/.env` only |

Any setting can be overridden by an environment variable named for its section and key:
`SAMPLES_COUNT=200`. `config.toml` also holds the values two parts of the code share, such as the
API's prefix and the field names, so the service, the dashboard and the review screen read them from
one place.

## Operating it

- **Logs:** one JSON line per event in `logs/YYYY-MM-DD.jsonl` and on stderr. Document text is
  never logged; contact details and ID-like numbers are redacted from everything that is.
- **Metrics:** each `http.request` line carries the method, path, status and time; each `llm.call`
  line one model call's tokens, latency and cost; each `extract.done` line the fields filled and
  emptied, and the extraction's cost and time.
- **Request id:** on every log line and in the `X-Request-ID` header of every response, and saved
  with each review.
- **Spans:** each extraction is one `extract` span recording how many fields the record fills and
  how many the check emptied, holding a `chat` span for the model call (tokens, cost, stop reason)
  and a `verify` span for the quote check, which names the fields it emptied and which Langfuse shows
  as a guardrail. Each evaluated document is one `eval` span with its scores, and a run's documents
  share one session. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `config/.env` and the
  spans go to Langfuse; unset, they stay off. Document text, prompts, answers and extracted values
  stay off spans unless `[spans] content` is on, and a log line written in a span carries its
  `trace_id`.
- **Reviews and exports:** with `[reviews] store = "postgres"` and `REVIEWS_DATABASE_URL` in
  `config/.env`, every review, each field's latest decision and every export is kept in Postgres. The
  schema is `backend/src/eeoc_intake/db/*.sql`, applied once each at startup and recorded in
  `schema_migrations`; a trigger refuses any change to an export once written. Each export follows
  the contract in `backend/src/eeoc_intake/contracts/review_export_v1.json`: the record after the
  decisions, the values the model read, the fields the quote check emptied, each decision, and when
  the review began and ended. With `[exports] folder` set, each export is also written there as
  `<review_id>-<time>.json`, for the data platform's loaders.
- **When something fails:** `GET /api/v1/health` shows the provider, the model and whether this is
  demo mode. A 422 means a PDF could not be read; a 502, the model's answer did not fit the record
  even after a repair; a 503, the model could not be reached or the spending limit was reached
  (look for `llm.error` in the log); a 429, the per-minute limit. An empty sample list means no
  samples were generated: run `make samples`.

## Permitted hours

Development, builds, tests, licence scans, deployments and data refreshes run only outside weekdays
7:00 AM to 5:00 PM in Chicago (America/Chicago, daylight saving included). Every job in this
repository's workflows starts with the permitted-hours check from
[utils](https://github.com/iamkevinstreet/utils#permitted-hours), which refuses a job that could
still be running when those hours begin, with 15 minutes kept in reserve. The daily run is set for
05:41 UTC, which is 11:41 PM or 12:41 AM in Chicago, and each of its jobs has a timeout, so a late
start cannot carry it into those hours. Dependabot opens its weekly updates on Saturday at 6:00 AM,
and the workflow that lands them runs at 09:17 UTC on weekdays, 3:17 or 4:17 AM in Chicago.

How fresh the data is: the warehouse is refreshed once a day, at night in Chicago, and nothing here
is real time. A night's run loads, builds and tests everything on DuckDB first, and the Databricks
and Snowflake jobs start only when that passes, so data that fails a test replaces nothing on
either. The copy in the lake is written under the day's date after the tests pass, and earlier
days stay as they were. On each platform dbt rebuilds one table at a time, so a run that stops part
way can leave some tables a day newer than others until the next run finishes; no page or app
reads those tables. When each run last finished is on the
[daily workflow's page](https://github.com/iamkevinstreet/eeoc-charge-intake/actions/workflows/daily.yml).
The EEOC's Table E1a is read from the EEOC's site on each run and changes when the EEOC publishes a
new year, about once a year; the review exports change when a live evaluation is run by hand.

What this does not control: GitHub may start a scheduled workflow late, which the check allows for;
Dependabot opens a security update when an advisory appears, at any hour; CodeQL's scan is a
security control and is left out; and nothing on GitHub stops a push.

## Testing

```sh
make check   # ruff, mypy (strict), kds-standards, ESLint, Stylelint, Prettier, tsc
make test    # the backend and review-screen tests
make eval    # the offline smoke run over the generated documents; no key, no network
```

Tests never call a model or the network: the offline stand-in and scripted answers take its place,
and `make test` runs the warehouse's tests too.
The Postgres tests run against `REVIEWS_TEST_DATABASE_URL`, a database they empty first; CI starts
one, and without it they are skipped. Tests write only to temporary folders, run from an empty
folder so no `config/.env` leaks in, generate their documents from fixed seeds, and never sleep:
retries take an injected wait. CI runs
the checks, the tests and the smoke run on every push to `main` and every pull request, with the
dependency audits, CodeQL and a secrets scan of the whole history. The live evaluation is started by
hand. Before it runs, one request that costs nothing asks the provider whether the key is
accepted, and a key it rejects stops the job with the name of the secret to renew. After it, a run
in which documents failed and no model call succeeded stops the job before anything is published.

## Security

Every value a reviewer sees has its quote checked against its page; nothing exports before every
field is decided; uploads are size-limited, must be PDFs and are never stored under their own names;
the service and the dashboard refuse to listen beyond this machine; requests for any other host name
are refused. Report a vulnerability privately as described in [SECURITY.md](SECURITY.md), which also
lists every control.

## Project layout

```
eeoc-charge-intake/
├── backend/        the service, extraction, evaluation and dashboard (Python)
│   ├── src/eeoc_intake/  core/, api/, evals/, dashboard/, db/ (the reviews schema), contracts/
│   └── tests/
├── frontend/       the review screen (React, TypeScript)
│   ├── src/            components/, lib/, styles/
│   └── tests/
├── warehouse/      the charge warehouse: dlt loads, the dbt project and the Airflow DAGs (Python)
├── config/         config.toml: every setting at its default; .env.example: the secrets' names
├── data/           results, saved extractions, replayed reviews and Tableau files; generated/ is not committed
├── docs/           diagrams.toml, the two SVGs it draws, and the review screen recording
└── .github/        CI, CodeQL, the live evaluation, Dependabot and the workflow that lands its updates, CODEOWNERS
```

## Dependency licences

The `licences` job in CI installs every dependency group and lists the licence each dependency
declares, direct and transitive: Python's from the installed packages, npm's from the lockfile. It
fails on a licence outside the allowed list that no person has reviewed.
[`config/licences.toml`](config/licences.toml), and
[`warehouse/config/licences.toml`](warehouse/config/licences.toml) for the warehouse, record the
packages a person has decided to keep, and the ones found and not yet decided, which pass with a
warning.

On Dec 6, 2026 it listed 114 Python packages for the backend, 226 for the warehouse and 303 npm
packages. 4 wait for review, each with what was found: `psycopg`, `psycopg-binary`,
`text-unidecode`, `databricks-zerobus-ingest-sdk`.

It reads what packages declare, not licence texts; it does not list system libraries, GitHub Actions
or what a hosted runner brings; and a pass means nothing new needs a look, not that anything is
owned or cleared.

## Contributing

Changes come in as pull requests. Every commit in one must be signed off under the [Developer
Certificate of Origin](DCO), version 1.1: its message ends with a line `Signed-off-by: Your Name
<you@example.com>` that names the commit's author, which `git commit --signoff` adds. The `dco`
workflow checks each pull request from another person.

A sign-off is your own statement that you wrote the contribution, or otherwise have the right to
submit it, under this repository's licence, Apache-2.0. It does not transfer ownership: you keep the
copyright in what you wrote. Neither the line nor the check proves the statement true or the title
to the work clean. Commits made before this policy carry no sign-off, and none is added after the
fact.

A pull request's checks do not start on a weekday between 7:00 AM and 5:00 PM in Chicago; they run
when it is pushed to, or run again, outside those hours.

## Changelog and license

Releases are listed in [CHANGELOG.md](CHANGELOG.md). Shared packages come from
[utils](https://github.com/iamkevinstreet/utils), pinned to one commit.

Parts of this repository were drafted with AI coding assistants. Every change was read, run and
tested before it was kept.

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
