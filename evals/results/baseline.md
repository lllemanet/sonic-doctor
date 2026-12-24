# Baseline: golden set, 2026-12-24

| | |
|---|---|
| Run | `runs/20261224T132541` (not in git, keep the folder) |
| Commit | `65046a0` (with `service_status`, step limit 15) |
| Agent model | `claude-haiku-5-5` |
| Judge model | `claude-haiku-5-5` (judge `68cb1f8`, scorer `c6a9b67`) |
| Golden set | `57fc979`, all 22 cases |
| Repeats | **2** (44 runs, no errors) |
| Mean | **4.86 of 5** (repeat 1: 4.82, repeat 2: 4.91) |
| Fabricated IDs | 1 |
| Agent cost | $0.15, judge calls not included |

## Scores per case

| case | scores | stage answered | cost USD |
|---|---|---|---|
| F01-a | 5 5 | config config | 0.0020 |
| F01-b | 5 5 | config config | 0.0034 |
| F02-a | 5 5 | config config | 0.0089 |
| F02-b | 5 5 | config config | 0.0026 |
| F03-a | 5 5 | config config | 0.0050 |
| F03-b | 5 5 | config config | 0.0057 |
| F04-a | 5 5 | config config | 0.0101 |
| F04-b | 5 5 | config config | 0.0047 |
| F05-a | 5 5 | routeorch routeorch | 0.0228 |
| F05-b | 5 5 | routeorch routeorch | 0.0224 |
| F06-a | 5 5 | portmgrd portmgrd | 0.0068 |
| F06-b | 5 5 | portmgrd portmgrd | 0.0052 |
| F07-a | 5 5 | config config | 0.0019 |
| F07-b | 5 5 | config config | 0.0018 |
| F08-a | 3 4 | config config | 0.0094 |
| F08-b | 3 4 | config config | 0.0073 |
| F09-a | 5 5 | process-down process-down | 0.0056 |
| F09-b | 5 5 | process-down process-down | 0.0039 |
| F10-a | 5 5 | process-down process-down | 0.0045 |
| F10-b | 5 5 | process-down process-down | 0.0051 |
| H01 | 5 5 | none none | 0.0042 |
| H02 | 5 5 | none none | 0.0019 |

## Known failure

- **F08: cause right, stage `config` instead of `qosorch`** (all 4 runs).
- F08-a-1 also has the one fabricated ID: it searched `DSCP_TO_TC_MAP*` and cited `DSCP_TO_TC_MAP|*`.
- F08-b-1 did not cite that `NO_SUCH_MAP` is missing.

## Earlier run

`runs/20261224T100530` (commit `6a30815`, 3 repeats, step limit 8, old prompt, no `service_status`): mean 4.30, 2 fabricated IDs.
