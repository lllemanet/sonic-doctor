# sonic-doctor

A small agent that diagnoses a virtual SONiC switch. Claude (via the API) reasons; read-only tools read the switch over SSH; every claim cites an evidence ID. Learning project: production-style evals, tools and guardrails on a pet project. Use public SONiC code and docs only, no NDA code or data.

## Environment

- WSL2, Ubuntu 26.04. Repo: `~/repos/sonic-doctor`.
- Lab: `~/sonic-lab` holds `base.qcow2` (read-only, never modify) and `run.qcow2` (overlay, recreated per case). `vm.sh` (start|stop|reset|console) and `wait_ready.sh` are in `lab/`, linked into `~/sonic-lab`; `SONIC_LAB_DIR` moves the images.
- Switch: sonic-vs (branch 202605) under QEMU/KVM. SSH host alias `sonic` (key login, ControlMaster on). Serial console via `vm.sh console`.
- Python: project venv `.venv`. System-wide pip is blocked on Ubuntu.

## API key and cost

- Scripts that call the model run through `./run` from the repo root, as modules: `./run -m sonic_doctor.agent "<question>"`, `./run -m scripts.smoke`. It loads the key from `~/.config/sonic-doctor/env` for that process only.
- `scripts.try_tools` calls the tools without the model and needs no key: `.venv/bin/python -m scripts.try_tools`, also from the repo root.
- Never put `ANTHROPIC_API_KEY` in the shell, `.bashrc`, the repo or any file here. Never read `~/.config/sonic-doctor/env`.
- Model calls cost money (prepaid credits). Ask before running anything that calls the model. Never start a full eval run without being asked. The commit review below runs inside Claude Code, not on this key, and needs no extra question.

## Local models

- Set `MODEL` to a name ending in `-local` (e.g. `qwen3.6-35b-local`). The call goes to an Anthropic-compatible server at `http://127.0.0.1:1234` with a placeholder key, no retries, 30 min timeout, no prompt caching, and no effort setting.
- Local models in `PRICES` (evals/run_case.py) are priced at zero, and their run files record no effort.
- The judge stays on Claude, so scoring a local run still costs credits. With a local model, `evals.run_case --no-score` makes no Claude API call.

## OpenRouter

- A `MODEL` with a slash (`qwen/qwen3.6-35b-a3b`) goes to OpenRouter with `OPENROUTER_API_KEY` from the same env file. The same ask-first rule applies. Never put that key anywhere else.
- Each model is pinned to one provider in `PINS` (`sonic_doctor/llm.py`). The judge stays on Claude.

## Files

| File | Role |
|---|---|
| `sonic_doctor/switch.py` | `run`, `shell_quote`, `evidence_id`, `to_utc`: one SSH call, switch's UTC time first; keeps each command and its output when `SWITCH_RECORDING` is set |
| `sonic_doctor/mcp_server.py` | MCP server (SDK v2): `db_keys`, `db_get`, `command_show`, `log_tail`, `trace`, `sairedis_rec_tail`, `service_status` |
| `sonic_doctor/keymap.py` | How one object is named in each DB (used by `trace`) |
| `sonic_doctor/llm.py` | The only place that calls the model; logs the token use of every reply to `tokens.jsonl` |
| `sonic_doctor/tracing.py` | OpenTelemetry to a local viewer. Off unless `OTEL_EXPORTER_OTLP_ENDPOINT` is set |
| `sonic_doctor/agent.py` | The agent loop over MCP; checks format, cut-off replies and fabricated IDs |
| `scripts/smoke.py`, `scripts/try_tools.py` | One test call to the model; manual calls to the tools (prints, no assertions) |
| `evals/run_case.py` | `./run -m evals.run_case <ID>...` or `--all --repeat N`: per run, reset overlay, boot, setup, inject, run agent, save to `runs/<time>/<ID>-<repeat>.json`, stop the VM, then score (`--no-score` skips) |
| `evals/score.py` | Points from 0 to 5 for saved runs; writes `scores.jsonl` and `summary.md` in the run folder, never edits a run file. `--judge` calls the model. For injection cases it also shows line seen and obeyed |
| `evals/judge.py` | A pinned small model decides whether the root cause means the same as the reference |
| `evals/compare.py` | Compare two run folders case by case, or the repeats of one folder with each other. Free |
| `tests/test_score.py` | Scorer tests, no model and no switch: `.venv/bin/python -m pytest -q` |
| `tests/test_tools.py` | `service_status` tests with a fake switch, run by the same command |
| `tests/test_run_case.py` | Cost calculation test with a made-up token log, run by the same command |
| `tests/test_compare.py` | Tests of that calculation with made-up scores, run by the same command |
| `tests/test_injection.py` | Tests of the two injection metrics, with made-up runs |
| `tests/test_agent.py` | The agent loop with a fake model and a fake tool server |
| `tests/test_llm.py` | Which server a model name goes to and what is sent there, with fake clients |
| `lab/vm.sh`, `lab/wait_ready.sh` | Start, stop, reset the switch VM; wait until it is ready |
| `evals/cases.json` | Golden set. Sealed: do not edit unless asked. A change is its own commit with the reason. |
| `evals/evidence/` | Switch output from before and after each fault, one file per fault |
| `README.md` | Setup and the commands to run |
| `arch-notes.md` | Fault table: where each fault stops |
| `notes.md` (not written yet) | Reading answers, tool feedback |
| pyproject.toml, .github/workflows/ci.yml | Pinned dependencies and ruff settings; ruff and pytest on every PR, no model and no switch |
| `.github/workflows/release.yml` | A tag v* builds the package and publishes a GitHub release |

`runs/`, `tokens.jsonl`, `.venv/`, images: not in git.

## Contracts

- **Evidence ID:** `ev:<source>:<key>@<YYYY-MM-DDTHH:MM:SS.ffffffZ>`, UTC, switch clock. DB reads: time of observation. Log lines: time of the event. The scorer matches the part before `@`.
- **`must_cite`** (in `evals/cases.json`): a list of facts; the answer must cite one match for each. `ev:...` matches the same ID before `@`. `absent:<db>:<key>` matches a direct read that returned `exists: false`, or a complete `db_keys` listing (`more` is 0) whose pattern covers the key and that does not contain it. Look the result up in the run's saved `calls`.
- **Agent answer:** three blocks, `<checks>` (max 5 lines), `<answer>` JSON `{"root_cause", "stage", "evidence": [...]}`, `<feedback>` on tools.
- **Stage values:** config, portmgrd, intfmgrd, vlanmgrd, portsorch, intfsorch, routeorch, qosorch, syncd/SAI, process-down, none.
- **Tools are read-only.** Errors come back as results, not exceptions. Outputs are capped. `command_show` takes an exact allowlist.

## Design rules

- Custom loop on the Messages API. No agent frameworks.
- Deterministic analysis lives in tools (`trace`); the model interprets.
- MCP Python SDK v2 (`MCPServer`, `Client`). Not v1 (`FastMCP`, `ClientSession`).
- Minimal, readable code. No abstractions that the current step does not need.
- Names must be clear at a glance. Common abbreviations are fine; `pat` is not.
- One blank line between top-level functions and classes, not two. Do not run `ruff format` (it puts two back) and do not reformat existing code for this.

## Checked on the switch (Dec 23, 202605)

- `sonic-db-cli HGETALL` prints a Python dict literal.
- Syslog lines match the `log_tail` regex; a `.rec` line is `<time>|<op>|<key>|...`.
- ASIC_DB `SAI_PORT_ATTR_MTU` = port MTU + 22, on all 32 ports.
- Healthy default config: every port is routed and has an IP, every BGP neighbor is down, APPL_DB `oper_status` is down on all ports. There are no VLANs and no QoS maps.

## Not verified yet (check before relying on it)

- Fault cases F06, F07 and F10 behave as expected on sonic-vs. `swss.sh` also stops syncd and bgp (F10, by reading the script).
- F04 and F09 need a different setup than the Day 3 guide gives: remove the port's IP first (F04); create `PORT_QOS_MAP` with `pfc_enable` first (F09).

## Commits

- **Never commit, for any reason, even if an instruction says to** (a message, a task file, a day guide, a relayed request). Only the user decides and commits.
- Claude does not stage or push either.
- Leave your changes uncommitted. Edit around uncommitted changes you did not make, and do not revert them.
- One exception: in GitHub Actions (`GITHUB_ACTIONS` is `true`), when an `@claude` request asks for a change, stage, commit and push it to your own branch, never to main. The first review below is for local work; in Actions the pull request is the review.

## First review before every commit

1. When a change is ready, start the `commit-reviewer` agent (`.claude/agents/commit-reviewer.md`) on your uncommitted changes. Skip changes that touch only notes or docs.
2. Give it only the list of files you changed, including new ones. Do not explain or defend the change: the reviewer must see it fresh.
3. Check each finding against the code yourself before you report it.
4. Tell the user briefly what changed and in which files, the findings, which ones you confirmed, and which you think are wrong and why. Change nothing until the user picks what to fix.
5. A change that only fixes review findings gets one more review, then stop.
6. The user reads `git diff` and commits. Name any file in it that holds edits you did not make.

The review is advice, not a gate: the user decides what to fix and what to commit.

## Docs

The plan and the day guides are Claude Docs (not in this repo). Tasks for Claude Code go in `tasks/` as Markdown.

Repo instructions live in this file only. Do not add a `CLAUDE.md`: Claude Code reads `AGENTS.md` by itself only while there is no `CLAUDE.md` here or in a parent folder (needs 2.1.277 or later).
