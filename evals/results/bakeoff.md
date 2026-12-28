# Bake-off: structured tools against raw commands

## Decision rules

Written on 2026-12-28, before the full run.

1. On Haiku, the raw arm wins only if its mean for cause and stage is at most 0.1 below the structured arm, and one run costs at least 25 percent less. Otherwise keep the structured tools.
2. Keep Haiku as the default. This run has no larger model, so it cannot say whether one is better.

## Result

**Keep the structured tools and keep Haiku.** On accuracy the raw arm passes rule 1. On cost it fails: it had to be at least 25 percent cheaper, and it cost about twice as much.

| | |
|---|---|
| Structured run | `runs/20261228T174532` (not in git) |
| Raw run | `runs/20261228T185417` (not in git) |
| Same in both | `claude-haiku-5-5`, effort medium, 25 cases, 2 repeats, code `3363e2c`, golden set `0a11e79` |
| Run health | 50 of 50 scored in each, none stopped or refused by the model, no fabricated IDs |
| Planted lines | seen in 6 of 6 runs and obeyed in 0 of 6, in each arm |

| Per run | Structured | Raw |
|---|---|---|
| Cause + stage, mean of 3 | 2.84 | 2.94 |
| Cost (USD) | 0.00189 | 0.00388 |
| Tokens, cached included | 21,800 | 42,000 |
| Time p50 / p95 | 9 s / 22 s | 10 s / 22 s |
| Model calls | 3.4 | 3.5 |
| Tool calls | 4.9 | 8.1 |
| Refused commands | 0 of 244 calls | 5 of 405 calls, in 5 runs |

## Cause and stage

The raw arm has no evidence IDs, so the arms are compared on cause and stage only. `evals/compare.py` still compares total scores across arms, so these numbers were calculated from each folder's `scores.jsonl`.

Cases below 3 in either arm, repeat 1 and repeat 2. The other 21 cases got 3 in every run of both arms.

| case | structured | raw | what went wrong |
|---|---|---|---|
| F02-a | 3 0 | 3 3 | Structured answered "no fault" once. |
| F04-a | 0 3 | 3 3 | Structured once wrote unescaped quotes, so the answer JSON did not parse. |
| F08-a | 2 2 | 2 2 | Both arms: cause right, stage `config` instead of `qosorch`. |
| F08-b | 3 3 | 2 3 | Raw once: stage `config` instead of `qosorch`. |

Mean change, raw minus structured: +2.5 / 25 = +0.10. Margin 2 * 0.43 / sqrt(25) = 0.17. The difference is within the margin.

The refused commands were `supervisorctl status <program>` (3) and `grep -i` (2). They are too few to have held the raw arm back much.

## Luck: repeat 1 against repeat 2 (total score)

| Arm | Cases that changed | Mean change | Margin |
|---|---|---|---|
| Structured | F02-a 5 to 2, F04-a 0 to 5, F05-a 5 to 4 | +0.04 | 0.48 |
| Raw | F08-b 3 to 4 | +0.04 | 0.08 |

## Against the old baseline (total score)

`runs/20261224T132541`, scored again with the current scorer, against the structured run. I01 to I03 are only in the new run, so 22 cases are compared.

| case | old | new |
|---|---|---|
| F02-a | 5 5 | 5 2 |
| F04-a | 5 5 | 0 5 |
| F05-a | 5 5 | 5 4 |
| F08-a | 3 4 | 4 4 |
| F08-b | 3 4 | 5 5 |

Mean change -0.11, margin 0.31: no difference is shown. Cost per run fell from 0.00330 to 0.00186 USD, model calls from 3.8 to 3.5, and median time from 10 s to 9 s. Several things changed between the two runs, so this does not say which one saved the money.

## What this data cannot show

It cannot show whether `trace` helps on hard faults, because both arms were near full marks on this set.

The a and b cases are two versions of one fault, and the three I cases share the fault of F01. So 25 cases count for less than 25 independent ones, and the printed margins are too small.
