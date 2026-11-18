# Results (full)

All ISCAS89 + ITC99 including b18 and b19, plus IWLS 2005 OpenCores designs (if yosys is installed); long timeouts; meant for a many-core CPU server.

Benchmark instances: **120** (60 circuits x init modes zero, rand).

## Stage 1a: ABC sequential flows (QoR ceiling)

Geometric-mean ratio vs. the original circuit (negative = better). `verify` counts the dsec/pdr outcome of each flow output vs. the original.

| flow | n | registers | AIG ANDs | mapped area | mapped delay | LUT-6 | verify |
|---|---|---|---|---|---|---|---|
| comb_dc2 | 120 | +0.0% | -20.2% | -14.5% | -8.6% | +0.2% | {'EQ': 115, 'UNDECIDED': 2, 'TIMEOUT': 3} |
| comb_resyn2 | 120 | +0.0% | -18.0% | -12.1% | -9.6% | +0.8% | {'EQ': 112, 'UNDECIDED': 5, 'TIMEOUT': 3} |
| scorr | 120 | -25.4% | -43.0% | -38.3% | -16.8% | -26.1% | {'EQ': 112, 'UNDECIDED': 3, 'TIMEOUT': 4, 'ERROR': 1} |
| scorr_dretime | 120 | -26.6% | -43.1% | -38.5% | -15.0% | -26.5% | {'EQ': 112, 'UNDECIDED': 3, 'TIMEOUT': 4, 'ERROR': 1} |
| vss_like | 120 | -26.6% | -43.8% | -39.1% | -16.2% | -26.8% | {'EQ': 110, 'UNDECIDED': 3, 'TIMEOUT': 6, 'ERROR': 1} |
| mindelay_ret | 120 | -7.0% | -43.0% | -36.5% | -24.7% | -19.7% | {'EQ': 108, 'NEQ': 3, 'UNDECIDED': 5, 'TIMEOUT': 3, 'ERROR': 1} |
| iter3 | 120 | -26.9% | -44.1% | -39.5% | -16.6% | -27.1% | {'EQ': 112, 'TIMEOUT': 5, 'ERROR': 1, 'UNDECIDED': 2} |

**ABC ceiling** (best verified mapped area per instance over all flows): -35.2% vs. original.

## Reset hazard in ABC retiming

Runs in which ABC's backward retiming could not compute initial values that reproduce the reset state (`The problem is unsatisfiable. DC latch values are used`). ABC then treats the moved registers as don't-care, later passes zero them, and the output may be inequivalent from reset. Only the NEQ ones are unsound; they are excluded from the ABC ceiling.

| source | runs | init fallback | fallback and NEQ | NEQ without fallback |
|---|---|---|---|---|
| flow comb_dc2 | 120 | 0 | 0 | 0 |
| flow comb_resyn2 | 120 | 0 | 0 | 0 |
| flow scorr | 120 | 0 | 0 | 0 |
| flow scorr_dretime | 120 | 0 | 0 | 0 |
| flow vss_like | 120 | 0 | 0 | 0 |
| flow mindelay_ret | 120 | 3 | 3 | 0 |
| flow iter3 | 120 | 0 | 0 | 0 |
| chain k=1 | 120 | 0 | 0 | 0 |
| chain k=2 | 120 | 1 | 1 | 0 |
| chain k=3 | 120 | 4 | 4 | 0 |
| chain k=4 | 120 | 5 | 5 | 0 |
| chain k=6 | 120 | 6 | 6 | 0 |

## Stage 1b: verifying retiming + resynthesis chains

Each chain applies k rounds of `retime -M 4; strash; dc2; dretime; dc2; retime -M 1; strash; dc2`. Timeout 600 s per run.

| k | engine | n | EQ | UNDECIDED | TIMEOUT | NEQ | median s | p90 s |
|---|---|---|---|---|---|---|---|---|
| 1 | dsec | 120 | 109 | 7 | 4 | 0 | 0.42 | 80.33 |
| 1 | pdr | 120 | 71 | 48 | 1 | 0 | 92.48 | 600.63 |
| 1 | dprove | 120 | 109 | 3 | 8 | 0 | 0.90 | 147.43 |
| 2 | dsec | 112 | 100 | 5 | 6 | 1 | 0.37 | 72.14 |
| 2 | pdr | 112 | 71 | 39 | 1 | 1 | 75.51 | 600.64 |
| 2 | dprove | 112 | 101 | 1 | 9 | 1 | 0.87 | 72.01 |
| 3 | dsec | 110 | 98 | 3 | 5 | 4 | 0.31 | 66.97 |
| 3 | pdr | 110 | 71 | 34 | 1 | 4 | 32.08 | 600.62 |
| 3 | dprove | 110 | 98 | 1 | 7 | 4 | 0.67 | 65.16 |
| 4 | dsec | 110 | 97 | 3 | 5 | 5 | 0.31 | 67.33 |
| 4 | pdr | 110 | 67 | 38 | 0 | 5 | 32.66 | 600.77 |
| 4 | dprove | 110 | 97 | 2 | 6 | 5 | 0.63 | 70.42 |
| 6 | dsec | 109 | 96 | 4 | 3 | 6 | 0.26 | 66.01 |
| 6 | pdr | 109 | 69 | 34 | 0 | 6 | 29.34 | 600.69 |
| 6 | dprove | 109 | 95 | 2 | 6 | 6 | 0.61 | 71.98 |

Instances that **no** engine proved within the timeout: k=1: 11/120, k=2: 11/112, k=3: 12/110, k=4: 13/110, k=6: 13/109

![verification](fig1_verification.png)

## Stage 2: sequential e-graph prototype

Ratios are geometric means of mapped area over instances where the prototype finished. `vs ceiling` compares e-graph+dc2 to the best verified ABC flow.

| ruleset | n ok | raw vs orig | +dc2 vs orig | +dc2 vs comb_dc2 | +dc2 vs ceiling | beats ceiling | verify | e-graphs with unsound unions |
|---|---|---|---|---|---|---|---|---|
| abl:1 round | 120 | -27.6% | -34.5% | -23.4% | +0.8% | 20/118 | {'EQ': 116, 'UNDECIDED': 4} | 0/120 |
| abl:ind+dc2, no saturation | 120 | -36.0% | -36.2% | -25.4% | -1.0% | 40/118 | {'EQ': 113, 'UNDECIDED': 4, 'TIMEOUT': 3} | 0/120 |
| abl:no dc2 between rounds | 120 | -29.0% | -35.3% | -24.4% | -0.5% | 28/118 | {'EQ': 118, 'UNDECIDED': 2} | 0/120 |
| abl:no retiming rules | 120 | -36.5% | -36.7% | -25.9% | -1.6% | 45/118 | {'EQ': 111, 'EQ(pdr)': 1, 'UNDECIDED': 6, 'TIMEOUT': 2} | 0/120 |
| abl:no retiming rules|P0.7 | 14 | -42.5% | -46.0% | -34.1% | +0.6% | 4/14 | {'EQ': 14} | 0/14 |
| abl:no retiming rules|P0.85 | 56 | -40.2% | -41.3% | -31.7% | -0.8% | 27/56 | {'EQ': 56} | 0/56 |
| comb | 120 | -9.4% | -19.4% | -5.7% | +24.4% | 7/118 | {'EQ': 120} | 0/120 |
| comb+retime | 120 | -8.2% | -19.3% | -5.6% | +24.6% | 7/118 | {'EQ': 120} | 0/120 |
| comb+retime+ind | 120 | -36.6% | -36.7% | -25.9% | -1.7% | 46/118 | {'EQ': 110, 'UNDECIDED': 7, 'TIMEOUT': 3} | 0/120 |
| comb+retime+ind|P0.7 | 44 | -35.2% | -37.4% | -27.6% | +2.1% | 14/44 | {'EQ': 44} | 0/44 |
| comb+retime+ind|P0.85 | 69 | -36.5% | -37.9% | -27.1% | +1.3% | 22/69 | {'EQ': 68, 'UNDECIDED': 1} | 0/69 |
| comb+retime+ind|P1 | 120 | -36.4% | -36.6% | -25.9% | -1.6% | 40/118 | {'EQ': 113, 'UNDECIDED': 6, 'TIMEOUT': 1} | 0/120 |
| comb+retime@abc | 112 | -35.6% | -35.6% | -24.7% | +0.6% | 44/112 | {'EQ': 109, 'EQ(pdr)': 1, 'UNDECIDED': 2} | 0/112 |
| comb+retime_agnostic | 60 | -8.3% | -18.2% | -4.1% | +29.4% | 3/58 | {'EQ': 25, 'NEQ_CEX': 31, 'NEQ(pdr)': 1, 'NEQ': 2, 'UNDECIDED': 1} | 56/60 |
| ovh:no history | 120 | -8.5% | -19.2% | -5.5% | +24.8% | 7/118 | {'EQ': 120} | 0/120 |
| seed:2 | 20 | -52.2% | -52.0% | -40.9% | +0.8% | 6/20 | {'EQ': 20} | 0/20 |
| seed:3 | 20 | -52.6% | -52.7% | -41.7% | -0.6% | 9/20 | {'EQ': 19, 'UNDECIDED': 1} | 0/20 |

**Clock-period-constrained extraction** (bound = f x AND depth of the input; unit-delay model). Ratios vs the original circuit after dc2 and mapping; `min-delay ABC` = verified `mindelay_ret` flow on the same instances.

| bound | n ok | met | AND depth | mapped delay | mapped area | min-delay ABC delay | min-delay ABC area | certificates |
|---|---|---|---|---|---|---|---|---|
| 1 x | 120 | 120 | -0.8% | -20.3% | -36.6% | -24.3% | -31.5% | 120/120 |
| 0.85 x | 69 | 69 | -20.2% | -25.4% | -37.9% | -25.7% | -33.1% | 69/69 |
| 0.7 x | 44 | 44 | -34.2% | -32.3% | -37.4% | -27.8% | -31.5% | 44/44 |

**Retiming rules under a clock-period bound** (ablation). `with` = comb+retime+ind, `without` = the same flow without retiming rules (comb+ind). `feasible` = runs whose extraction met the bound; ratios vs the original on instances where both met it.

| bound | feasible with | feasible without | n both | AND depth with | AND depth without | delay with | delay without | area with | area without |
|---|---|---|---|---|---|---|---|---|---|
| 0.7 x | 44/120 | 14/120 | 12 | -35.6% | -35.8% | -32.8% | -22.1% | -40.1% | -39.1% |
| 0.85 x | 69/120 | 56/120 | 48 | -20.3% | -19.5% | -30.7% | -27.5% | -43.0% | -43.6% |

Runs that did not finish: {'EXTRACT_FAIL': 297}

![audit](fig3_audit.png)

![qor](fig2_qor.png)

## Certificates

Every e-graph result is certified: the merge history becomes a certificate (scripts/certify.py) that the standalone checker (scripts/certcheck.py) replays in a separate process. For `@abc` runs the certificate covers the e-graph step (seed to output). `SEC` = best of dsec/pdr/dprove on the same output.

| ruleset | runs | accepted | rejected | median check s | max check s | median certificate KB | median steps | SEC undecided, certificate accepted |
|---|---|---|---|---|---|---|---|---|
| abl:1 round | 120 | 120 | 0 | 0.647 | 149.128 | 1281 | 16057 | 4 |
| abl:ind+dc2, no saturation | 120 | 120 | 0 | 0.331 | 4112.684 | 101 | 308 | 7 |
| abl:no dc2 between rounds | 120 | 120 | 0 | 1.645 | 108.942 | 3662 | 45802 | 2 |
| abl:no retiming rules | 120 | 120 | 0 | 1.939 | 4059.928 | 3718 | 37132 | 8 |
| abl:no retiming rules|P0.7 | 14 | 14 | 0 | 1.248 | 3.345 | 2596 | 35382 | 0 |
| abl:no retiming rules|P0.85 | 56 | 56 | 0 | 1.298 | 18.733 | 2955 | 35704 | 0 |
| comb | 120 | 120 | 0 | 0.454 | 3.774 | 1399 | 10514 | 0 |
| comb+retime | 120 | 120 | 0 | 0.501 | 4.225 | 1358 | 14678 | 0 |
| comb+retime+ind | 120 | 120 | 0 | 1.933 | 4034.298 | 3708 | 46058 | 10 |
| comb+retime+ind|P0.7 | 44 | 44 | 0 | 1.669 | 2.287 | 3260 | 45007 | 0 |
| comb+retime+ind|P0.85 | 69 | 69 | 0 | 1.608 | 12.537 | 3417 | 45547 | 1 |
| comb+retime+ind|P1 | 120 | 120 | 0 | 1.828 | 4119.085 | 3708 | 45622 | 7 |
| comb+retime@abc | 112 | 112 | 0 | 0.452 | 0.931 | 1158 | 14779 | 2 |
| comb+retime_agnostic | 60 | 16 | 44 | 0.336 | 3.315 | 765 | 5860 | 0 |
| seed:2 | 20 | 20 | 0 | 1.620 | 13.731 | 3420 | 45142 | 0 |
| seed:3 | 20 | 20 | 0 | 1.571 | 12.293 | 3527 | 47920 | 1 |

Combinational resynthesis steps (ABC dc2) certified by the checker's comb certificate: {'ACCEPT': 1355}. With certification on, every reported `+dc2` result is covered by a chain of accepted certificates.


![certificates](fig5_cert.png)


## Standard-cell results (NanGate 45 nm open cell library)

ABC `map` with the NanGate 45 nm library; area includes one DFF_X1 per register; delay from ABC static timing. Geometric means vs the original circuit.

| design flow | n | area | delay |
|---|---|---|---|
| ABC iter3 | 112 | -23.7% | -5.0% |
| ABC vss_like | 110 | -23.2% | -6.1% |
| ABC mindelay_ret | 108 | -11.2% | -12.5% |
| SeqCert comb+retime+ind | 120 | -24.7% | -11.1% |
| SeqCert comb+retime+ind|P0.7 | 44 | -18.5% | -33.5% |
| SeqCert comb+retime+ind|P0.85 | 69 | -21.7% | -18.0% |
| SeqCert comb+retime+ind|P1 | 120 | -24.7% | -10.8% |

## Component ablation

Same instances for every row (those where all variants finished). Mapped area after the certified dc2 step; `vs ceiling` = best verified ABC flow.

| variant | n | area vs orig | registers vs orig | delay vs orig | vs ceiling | beats ceiling | median time s |
|---|---|---|---|---|---|---|---|
| comb+retime+ind | 120 | -36.7% | -22.9% | -19.5% | -1.7% | 46/118 | 762 |
| abl:1 round | 120 | -34.5% | -21.5% | -17.4% | +0.8% | 20/118 | 206 |
| abl:ind+dc2, no saturation | 120 | -36.2% | -21.9% | -18.1% | -1.0% | 40/118 | 4 |
| abl:no dc2 between rounds | 120 | -35.3% | -22.0% | -18.0% | -0.5% | 28/118 | 751 |
| abl:no retiming rules | 120 | -36.7% | -22.0% | -19.7% | -1.6% | 45/118 | 280 |

## CP-SAT seed variance

20 instances, 3 seeds each: spread of mapped area (max-min)/min median 1.35%, max 8.51%.

## Overhead of recording the merge history

Saturation time with history / without, same instances (120): geometric mean 1.30x, max 3.31x.

## Runtime

| step | n | median s | p90 s | max s |
|---|---|---|---|---|
| ABC comb_dc2 | 120 | 0.2 | 1.8 | 13.8 |
| ABC comb_resyn2 | 120 | 0.2 | 1.3 | 15.4 |
| ABC scorr | 120 | 0.2 | 9.1 | 439.6 |
| ABC scorr_dretime | 120 | 0.2 | 10.6 | 447.3 |
| ABC vss_like | 120 | 0.2 | 14.4 | 479.6 |
| ABC mindelay_ret | 120 | 0.2 | 9.8 | 443.6 |
| ABC iter3 | 120 | 0.3 | 16.6 | 695.6 |
| comb+retime | 120 | 309.2 | 323.7 | 2039.0 |
| comb+retime+ind | 120 | 761.9 | 1003.1 | 19289.2 |
| comb+retime+ind|P1 | 120 | 1036.3 | 1297.0 | 19925.7 |
| certificate check (+ind) | 120 | 1.9 | 22.2 | 4034.3 |

## Stage 3a: reset hazards in ABC retiming

Each command or chain is applied once to every instance (all-zero reset plus several random reset states). `NEQ` = not equivalent from reset (dsec, or a BMC counterexample when dsec cannot decide). `gain` = geometric-mean delay and area of the corrupted outputs relative to the best correct output on the same instance (negative = the wrong circuit looks better).

| command | runs | fallback | NEQ | circuits hit | NEQ w/o fallback | undecided | delay gain of NEQ | area gain of NEQ |
|---|---|---|---|---|---|---|---|---|
| retime | 540 | 133 | 132 | 18 | 0 | 1 | +8.7% | +7.9% |
| retime_M2 | 540 | 271 | 269 | 42 | 0 | 8 | +51.1% | +14.1% |
| retime_M3 | 540 | 132 | 131 | 17 | 0 | 0 | +17.7% | +4.5% |
| retime_M4 | 540 | 2 | 2 | 2 | 0 | 1 | +5.6% | +6.1% |
| retime_M6 | 540 | 0 | 0 | 0 | 0 | 0 | n/a | n/a |
| dretime | 540 | 0 | 0 | 0 | 0 | 0 | n/a | n/a |
| dretime_b | 540 | 0 | 0 | 0 | 0 | 0 | n/a | n/a |
| dretime_m | 540 | 0 | 0 | 0 | 0 | 6 | n/a | n/a |
| chain1 | 540 | 2 | 2 | 2 | 0 | 57 | -14.8% | +42.5% |
| chain2 | 503 | 9 | 9 | 4 | 0 | 47 | +3.2% | +3.0% |
| chain4 | 495 | 25 | 25 | 10 | 0 | 45 | +30.0% | +0.5% |
| chain6 | 495 | 29 | 29 | 12 | 0 | 40 | +34.3% | +0.6% |

Instances with at least one corrupted output: **295/540**; circuits: **45/60**.

![hazard](fig4_hazard.png)

## Stage 3c: Yosys sequential flows

Yosys passes that may move registers, applied to the same instances. `registers kept` = output has the same number of registers as the input.

| flow | runs | OK | NEQ from reset | undecided | registers kept | interface mismatch | error |
|---|---|---|---|---|---|---|---|
| yosys abc -dff | 540 | 531 | 0 | 40 | 450 | 9 | 0 |
| yosys abc -dff -D 1 | 540 | 531 | 0 | 40 | 450 | 9 | 0 |
| yosys abc9 -dff | 540 | 531 | 0 | 58 | 450 | 9 | 0 |

## Stage 3b: register-bounded chains

Each round: `dretime -m; strash; dc2; dretime; dc2` (min-register and most-forward retiming only). `registers` = geometric-mean register count relative to the input.

| k | chains | registers | engine | EQ | UNDECIDED | TIMEOUT | NEQ | median s | p90 s |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 120 | +1.5% | dsec | 112 | 4 | 4 | 0 | 0.13 | 73.87 |
| 1 | 120 | +1.5% | pdr | 78 | 42 | 0 | 0 | 5.52 | 600.31 |
| 1 | 120 | +1.5% | dprove | 112 | 1 | 7 | 0 | 0.47 | 75.02 |
| 2 | 120 | +2.2% | dsec | 112 | 5 | 3 | 0 | 0.13 | 68.83 |
| 2 | 120 | +2.2% | pdr | 79 | 41 | 0 | 0 | 7.26 | 600.34 |
| 2 | 120 | +2.2% | dprove | 112 | 1 | 7 | 0 | 0.52 | 70.77 |
| 4 | 120 | +2.6% | dsec | 111 | 5 | 4 | 0 | 0.13 | 58.95 |
| 4 | 120 | +2.6% | pdr | 77 | 43 | 0 | 0 | 19.68 | 600.40 |
| 4 | 120 | +2.6% | dprove | 111 | 1 | 8 | 0 | 0.52 | 61.66 |
| 6 | 120 | +2.7% | dsec | 108 | 8 | 4 | 0 | 0.12 | 81.58 |
| 6 | 120 | +2.7% | pdr | 78 | 42 | 0 | 0 | 12.76 | 600.37 |
| 6 | 120 | +2.7% | dprove | 108 | 2 | 10 | 0 | 0.51 | 165.17 |

Chains that **no** engine decided: k=1: 8/120, k=2: 8/120, k=4: 9/120, k=6: 12/120

## Stage 4: mutation testing of the checker

Random corruptions of accepted certificates. An accepted mutant is fine only if the circuit the checker certifies is equivalent to the circuit the mutant claims (`accepted, EQ`); `accepted, NEQ` would be a checker soundness bug.

| mutation | mutants | rejected | accepted, EQ | accepted, NEQ | accepted, undecided |
|---|---|---|---|---|---|
| choice_swap | 973 | 971 | 2 | 0 | 0 |
| init_flip | 1000 | 1000 | 0 | 0 | 0 |
| invariant_tamper | 325 | 324 | 1 | 0 | 0 |
| rule_rename | 950 | 950 | 0 | 0 | 0 |
| step_drop | 1000 | 93 | 907 | 0 | 0 |
| step_retarget | 1000 | 1000 | 0 | 0 | 0 |
| table_rewire | 1000 | 1000 | 0 | 0 | 0 |
| union_inject | 1000 | 1000 | 0 | 0 | 0 |

## Stage 4b: DRAT-verified certificate checking

30 certificates re-checked with every UNSAT answer verified by drat-trim: 30 accepted, 0 rejected, 0 timeout/error; DRAT-verified queries 23; time ratio DRAT / solver geometric mean 0.74x

## Induction (comb+retime+ind, all rounds)

OK = signal correspondence over all nodes; OK_LATCH = register correspondence after the node-level fixpoint ran out of time: OK 353, OK_LATCH 4, TIMEOUT 3

## dc2 certificates re-checked with the sweeping checker

2781 combinational certificates: 2781 accepted, 0 rejected, 0 timeout/error; time median 0.16 s, max 3596.9 s; internal merges proved 5963543.

## Go / no-go indicators

- Verification bottleneck (k>=2, no engine proves EQ): 49/441 = 11.1% of chains.
- ABC ceiling vs original (mapped area): -35.2%.

Interpretation guide: see README.md, section 'How to read the results'.
