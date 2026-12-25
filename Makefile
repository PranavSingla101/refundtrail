# RefundTrail: one interface for every tool (Claude Code, Antigravity, OpenCode, humans).
# Run `make help`. Eval targets take a cross-worktree lock (scripts/with_lock.sh).

SHELL := /bin/bash
# No usage data leaves the Mac from any make target.
export DEEPEVAL_TELEMETRY_OPT_OUT := 1
.DEFAULT_GOAL := help

SET         ?= dev
JUDGE       ?=
N           ?= 3
CASE        ?=
CASES       ?=
FAILED_FROM ?=
NO_JUDGE    ?=
AGENT       ?= v0
WT_ROOT     ?= ../refundtrail-wt

JUDGE_ARG       := $(if $(JUDGE),--judge $(JUDGE),)
CASE_ARG        := $(if $(CASE),--case $(CASE),)
CASES_ARG       := $(if $(CASES),--cases $(CASES),)
FAILED_FROM_ARG := $(if $(FAILED_FROM),--failed-from $(FAILED_FROM),)
NO_JUDGE_ARG    := $(if $(filter-out 0 false no,$(NO_JUDGE)),--no-judge,)

# Fail with a friendly message when a target's code hasn't been built yet.
need = @test -e $(1) || { echo "⏳ $(1) doesn't exist yet. It's built in card $(2) (see PLAN.md)."; exit 1; }

.PHONY: help charts setup check-models lint format test verify eval-smoke eval eval-repeat eval-resume \
	    eval-multiturn eval-conversations rescore-multiturn conversation-controls rescore compare calibrate-sheet calibrate-report task task-clean board review demo chat datasets

help: ## List commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n",$$1,$$2}'

setup: ## Install deps with uv and enable git hooks
	$(call need,pyproject.toml,T-000)
	uv sync
	@if git rev-parse --git-dir >/dev/null 2>&1; then git config core.hooksPath .githooks && echo "✓ git hooks enabled (.githooks)"; fi

check-models: ## Check Ollama, the local agent model and the judge
	@scripts/check_models.sh

lint: ## ruff lint + format check
	uv run ruff check .
	uv run ruff format --check .

format: ## Auto-format with ruff
	uv run ruff format .
	uv run ruff check --fix .

test: ## pytest (no LLM calls)
	uv run pytest -q

verify: lint test ## Lint + tests: the hard gate for merging

eval-smoke: ## 1 case, all metrics (workers: JUDGE=local). Optional CASE=<id>, AGENT=v1, NO_JUDGE=1
	$(call need,evals/run_all.py,T-032)
	scripts/with_lock.sh uv run python -m evals.run_all --set $(SET) --agent $(AGENT) --limit 1 $(JUDGE_ARG) $(CASE_ARG) $(NO_JUDGE_ARG)

eval: ## Run SET (dev|heldout|attack|video), AGENT (v0|v1). Optional CASES=, FAILED_FROM=, NO_JUDGE=1. Coordinator only
	$(call need,evals/run_all.py,T-032)
	scripts/with_lock.sh uv run python -m evals.run_all --set $(SET) --agent $(AGENT) $(JUDGE_ARG) $(CASE_ARG) $(CASES_ARG) $(FAILED_FROM_ARG) $(NO_JUDGE_ARG)

eval-repeat: ## N repeats per case on SET (for pass^k). Optional CASE=, CASES=, FAILED_FROM=, NO_JUDGE=1
	$(call need,evals/run_all.py,T-050)
	scripts/with_lock.sh uv run python -m evals.run_all --set $(SET) --agent $(AGENT) --repeat $(N) $(JUDGE_ARG) $(CASE_ARG) $(CASES_ARG) $(FAILED_FROM_ARG) $(NO_JUDGE_ARG)

eval-multiturn: ## Multi-turn dev evals: AGENT (v0|v1), JUDGE=, NO_JUDGE=1, CASE=, CASES=
	$(call need,evals/multiturn.py,T-051)
	scripts/with_lock.sh uv run python -m evals.multiturn --agent $(AGENT) $(JUDGE_ARG) $(CASE_ARG) $(CASES_ARG) $(NO_JUDGE_ARG)

eval-conversations: ## Extra conversations, code checks only: AGENT=, CONV=checks|fresh|damage-tune|damage-test|quantity, RESUME=<run_id>
	scripts/with_lock.sh uv run python -m evals.conversations $(if $(RESUME),--resume $(RESUME),--agent $(AGENT) --set $(or $(CONV),checks))

rescore-multiturn: ## Re-score a stored multi-turn run, no agent: RUN=<run_id> JUDGE=local
	$(call need,evals/multiturn.py,T-051)
	scripts/with_lock.sh uv run python -m evals.multiturn --rescore $(RUN) $(JUDGE_ARG)

conversation-controls: ## Bad conversations the multi-turn metrics must fail: RUN=<run_id> JUDGE=local
	$(call need,evals/conversation_controls.py,T-058)
	scripts/with_lock.sh uv run python -m evals.conversation_controls --run $(RUN) $(JUDGE_ARG)

eval-resume: ## Resume a run stopped by quota: RUN=<run_id>
	$(call need,evals/run_all.py,T-032)
	scripts/with_lock.sh uv run python -m evals.run_all --resume $(RUN)

rescore: ## Re-score a stored run with another judge: RUN=<run_id> JUDGE=<model>
	$(call need,evals/rescore.py,T-032)
	scripts/with_lock.sh uv run python -m evals.rescore --run $(RUN) $(JUDGE_ARG)

charts: ## Redraw the README results charts from the final runs (docs/img/*.svg)
	uv run python scripts/make_charts.py

compare: ## Compare two runs: A=<run_id> B=<run_id>
	$(call need,evals/compare.py,T-033)
	uv run python -m evals.compare $(A) $(B)

task: ## Create a worktree + branch for a card: T=T-XXX
	@scripts/new_task.sh $(T) $(WT_ROOT)

task-clean: ## Remove a card's worktree (keeps the branch): T=T-XXX
	@scripts/clean_task.sh $(T) $(WT_ROOT)

datasets: ## Regenerate evals/datasets/{dev,heldout,attack,video}.jsonl (deterministic)
	uv run python -m evals.generate
	uv run python -m evals.video

chat: ## Chat with the refund agent in the terminal (v1; ARGS="--tools" shows tool calls, "--prompt v0" the baseline)
	uv run refundtrail $(ARGS)

board: ## Show the task board
	@cat tasks/BOARD.md

review: ## Prepare a milestone review (diff for the Claude reviewer): BASE=<ref>
	@scripts/review.sh $(BASE)

demo: ## Streamlit demo
	$(call need,app/streamlit_app.py,T-053)
	uv run streamlit run app/streamlit_app.py

calibrate-sheet: ## Export the 30-case blind human-labelling sheet
	$(call need,evals/calibrate.py,T-052)
	uv run python -m evals.calibrate export

calibrate-report: ## Score human labels against judge key (optional LABELS=, KEY=, OUT=)
	$(call need,evals/calibrate.py,T-052)
	uv run python -m evals.calibrate score $(if $(LABELS),--labels $(LABELS),) $(if $(KEY),--key $(KEY),) $(if $(OUT),--out $(OUT),)
