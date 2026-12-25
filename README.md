# sonic-doctor

A small agent that diagnoses a virtual SONiC switch. Claude reasons, read-only tools read the switch over SSH, and every claim cites an evidence ID.

Run every command from the repo root.

## Setup

Needs the `sonic` SSH host alias, the lab in `~/sonic-lab`, and the API key in `~/.config/sonic-doctor/env` as `ANTHROPIC_API_KEY=...`.

```bash
python3 -m venv .venv
.venv/bin/pip install -e . --group dev    # versions are in pyproject.toml; needs pip 25.1+
```

## Start the switch

```bash
~/sonic-lab/vm.sh stop
~/sonic-lab/vm.sh reset      # optional: back to a clean switch, drops all changes on it
~/sonic-lab/vm.sh start
~/sonic-lab/wait_ready.sh    # returns when the switch is ready
```

`~/sonic-lab/vm.sh console` opens the serial console. Leave it with `Ctrl+]`.

The two scripts live in `lab/`. Link them into the lab folder once:

```bash
ln -sfn "$PWD/lab/vm.sh" ~/sonic-lab/vm.sh
ln -sfn "$PWD/lab/wait_ready.sh" ~/sonic-lab/wait_ready.sh
```

`vm.sh` takes the disk images from `SONIC_LAB_DIR` (default `~/sonic-lab`).

## Run the agent (costs API credits)

```bash
./run -m sonic_doctor.agent "Why is Ethernet8 down?"
./run -m scripts.smoke       # one small call, checks the key and the model
```

`./run` loads the API key for that one process. The agent prints its answer and saves the run in `runs/`. Token use goes to `tokens.jsonl`.

## Run golden set cases (costs API credits)

```bash
./run -m evals.run_case F02-a F05-a          # these cases once
./run -m evals.run_case --all --repeat 3     # the whole golden set, three times
./run -m evals.run_case F02-a --no-score     # run and save only, score later
```

Each run stops and resets the switch (changes on it are lost), boots it, runs the case's setup and inject commands, asks the agent, and stops the switch. The batch stops after 3 errors in a row.

Each batch writes to `runs/<time>/`:

| File | Holds |
|---|---|
| `<case ID>-<repeat>.json` | One run: the answer, tool calls, model, tokens and cost, golden set and code version |
| `scores.jsonl` | One line per scoring of a run; the last line for a file counts (not with `--no-score`) |
| `summary.md` | Scores, stages and cost per case, and the mean score (not with `--no-score`) |
| `feedback.md` | What the agent said about its tools |

The cost in a run file covers the agent only. Judge calls are in `tokens.jsonl` with the tag `judge`.

## Score saved runs

```bash
.venv/bin/python -m evals.score runs/<time>/*.json       # free: code points and stored verdicts
./run -m evals.score --judge runs/<time>/*.json          # judge what has no verdict (costs credits)
```

A run scores up to 5: root cause 2, stage 1, valid evidence 1, no fabricated evidence 1. The total is empty until the root cause is judged.

## Test (free)

```bash
.venv/bin/python -m pytest -q
```

## Call the tools without the model (free)

```bash
.venv/bin/python -m scripts.try_tools
```

Edit the list in `scripts/try_tools.py` to choose the calls.

## Use the tools in Claude Code

```bash
claude mcp add sonic -s local -e PYTHONPATH="$PWD" -- "$PWD/.venv/bin/python" -m sonic_doctor.mcp_server
claude mcp get sonic         # shows whether it connects
```

## Layout

| Folder | Holds |
|---|---|
| `sonic_doctor/` | The agent, the MCP server and what they use |
| `evals/` | The golden set, the case runner, the scorer, the judge and the evidence for each fault |
| `tests/` | Tests for the scorer, the tools and the cost calculation |
| `lab/` | Scripts that start, stop and reset the switch VM |
| `scripts/` | Manual checks |

Contracts and rules are in `AGENTS.md`.
