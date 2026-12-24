########################################################################
#                                                                      #
#                               Makefile                               #
#                                                                      #
########################################################################
# Author:            Kevin Street
# Created on:        2026-10-14
# Last modified on:  2026-12-24
#
# Runs each routine task with one command: install, run, samples,
# check, test, eval, publish, reviews, audit and the warehouse. CI runs
# the same targets. Run them from the repository root, where config/
# and data/ are found; the warehouse's own targets run in warehouse/.

UV := uv run --project backend --no-sync
NPM := npm --prefix frontend
WAREHOUSE := $(MAKE) --no-print-directory -C warehouse
# Our own packages install from git, not PyPI, so the PyPI audit leaves them out.
KDS := kds-args kds-settings kds-logs kds-llm kds-evals kds-synthetic kds-standards kds-diagrams
AUDIT_FILE := data/generated/requirements-audit.txt
# Pillow 13.0.0, which only reportlab asks for: ImageMath's integer divide or modulo of INT32_MIN
# by -1 crashes the process (GHSA-rr9w-vmjp-9cg9), and no release mends it yet. Only ImageMath
# reaches that code, and no package installed here imports it: reportlab takes Image and
# ImageChops. Drop this once a mended Pillow is out.
AUDIT_IGNORES := CVE-2026-137940

.PHONY: install run api web samples dashboard check check-backend check-frontend \
	check-warehouse test test-backend test-frontend test-warehouse eval publish reviews audit \
	audit-backend audit-frontend audit-warehouse diagrams build warehouse

install:  ## The backend (with the dashboard), the frontend and the warehouse, each from its lockfile
	uv sync --project backend --locked --all-extras
	$(NPM) ci
	$(WAREHOUSE) install

run:  ## The API on :8000 and the review screen on :5173 together; Ctrl-C stops both
	$(MAKE) -j2 api web

api:  ## The review service alone; in demo mode it answers for the generated samples
	$(UV) python -m eeoc_intake.api

web:  ## The review screen alone; it proxies /api/v1 to :8000
	$(NPM) run dev

samples:  ## Generate the test documents and cases.jsonl into data/generated
	$(UV) python -m eeoc_intake.core.generate

dashboard:  ## The evaluation dashboard on :8050
	$(UV) python -m eeoc_intake.dashboard

check: check-backend check-frontend check-warehouse  ## Every linter, formatter, type check and the code standard

check-backend:
	$(UV) ruff check backend
	$(UV) ruff format --check backend
	cd backend && uv run --no-sync mypy src tests
	$(UV) kds-standards check .

check-frontend:
	$(NPM) run lint
	$(NPM) run format:check
	$(NPM) run typecheck

test: test-backend test-frontend test-warehouse  ## Every test, offline and deterministic

test-backend:
	cd backend && uv run --no-sync pytest -W error

test-frontend:
	$(NPM) test

eval: samples  ## The offline smoke run: the stand-in answers; no key, no network
	LLM_PROVIDER=fake $(UV) python -m eeoc_intake.evals.run --name offline

publish:  ## After a live run: the figures, the Tableau CSV files, the index and the replayed reviews
	$(UV) python -m eeoc_intake.dashboard --export-figures
	$(UV) python -m eeoc_intake.evals.export
	$(UV) python -m eeoc_intake.evals.index
	$(MAKE) reviews

reviews:  ## Each live run's documents replayed as reviewed exports, into data/reviews
	$(UV) python -m eeoc_intake.evals.replay

audit: audit-backend audit-frontend audit-warehouse  ## Known vulnerabilities in every locked dependency

audit-backend:
	mkdir -p data/generated
	uv export --project backend --locked --all-extras --all-groups --no-emit-project \
		$(addprefix --no-emit-package ,$(KDS)) --format requirements.txt -o $(AUDIT_FILE) --quiet
	$(UV) pip-audit --strict --require-hashes --disable-pip -r $(AUDIT_FILE) \
		$(addprefix --ignore-vuln ,$(AUDIT_IGNORES))

audit-frontend:
	$(NPM) audit --audit-level=moderate

diagrams:  ## Redraw docs/architecture.svg and docs/flow.svg from docs/diagrams.toml
	$(UV) kds-diagrams docs/diagrams.toml

build:  ## The production review screen, in frontend/dist, which the service serves at /
	$(NPM) run build

check-warehouse:
	$(WAREHOUSE) check

test-warehouse:
	$(WAREHOUSE) test

audit-warehouse:
	$(WAREHOUSE) audit

warehouse:  ## Load the review exports and the EEOC's statistics, then build and test every model
	$(WAREHOUSE) load build
