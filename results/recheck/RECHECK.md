# SEC re-verification of the undecided items

Host server2, CPU AMD EPYC 7282 16-Core Processor, 64 logical CPUs; 50 runs at a time, 600 s per engine (same ABC binary, engines and limit as the paper). Wall time 3739 s.

Load average (1 min) during the run: median 59.4, max 60.1 (125 samples, 30 s apart); logical CPUs 64.

CPU time / wall time of SEC runs longer than 10 s: median 1.00, 10th percentile 1.00, min 1.00 (n = 312).

Files: 104/104 present; register/AND count mismatches: 0.


## Result per category

| category | total | undecided before | still undecided | now EQ | now NEQ | before on server1 | still undecided of those |
|---|---|---|---|---|---|---|---|
| chains | 441 | 33 | 33 | 0 | 0 | 10 | 10 |
| bounded | 360 | 29 | 29 | 0 | 0 | 26 | 26 |
| outputs | 1295 | 42 | 42 | 0 | 0 | 20 | 20 |

Run statuses: {'TIMEOUT': 131, 'UNDECIDED': 181}

## Checks


CHECK: PASS
