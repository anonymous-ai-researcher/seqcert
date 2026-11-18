# Data dictionary

All result files are plain CSV. Paths inside them are relative to the repository root and point into `work/`,
the directory that a run creates (circuits, e-graphs, certificates); `work/` is not shipped because of its size
and is rebuilt by the run scripts.

An *instance* is a pair (`circuit`, `init`): a benchmark circuit with the all-zero reset state (`zero`) or a random
one (`rand`, or `rand1` to `rand8` in the RQ1 files). Circuit names carry their suite as a prefix
(`iscas89-`, `iscas99-` for ITC99, `iwls05-`).

Common metric columns (with a prefix such as `t_`, `o_`, `raw_`, `dc2_` where several circuits are measured in one row):

| column | meaning |
|---|---|
| `pi`, `po`, `lat`, `and`, `lev` | primary inputs, primary outputs, registers, AND vertices and AND depth (ABC `print_stats`) |
| `map_area`, `map_delay` | ABC `map` with the generic library `lib/generic.genlib`; registers excluded |
| `lib_area`, `lib_delay` | NanGate 45 nm (typical corner); the area adds one `DFF_X1` per register |
| `lut6`, `lut6_depth` | 6-input LUT mapping (not used in the paper) |
| `init_fallback`, `dc_latches` | ABC printed `DC latch values are used` (no consistent initial values found); number of such registers |

Verdict values: `EQ` equivalent from reset, `NEQ` inequivalent from reset (`NEQ_CEX`: with a simulated counterexample),
`UNDECIDED` the engine gave up, `TIMEOUT` the limit was hit, `ERROR` the tool failed. A suffix `(pdr)` names the engine
that decided after `dsec` did not.

## `results/full/` (first and second run merged; the data behind the paper)

| file | rows | one row is | used for |
|---|---|---|---|
| `benchmarks.csv` | 120 | an instance and its metrics before synthesis | all research questions |
| `rules_check.txt` | 30 rules | the D+1 checks of Lemma 2 for each rule of the engine | Sec. II, rule table |
| `stage1_qor.csv` | 960 | an instance and one of the seven ABC flows (`flow`), with its verification (`verify`) | ABC ceiling, RQ3 |
| `stage1_chains.csv` | 600 | an instance and a chain of `k` rounds of retiming and resynthesis (`status`: `OK` or `CHAIN_FAIL`) | RQ2 |
| `stage1_verif.csv` | 1683 | a completed chain and one SEC engine (`method` in `dsec`, `pdr`, `dprove`) | RQ2 |
| `stage2_egraph.csv` | 1772 | a SeqCert run: instance and configuration (`ruleset`) | RQ3, RQ4, RQ5 |
| `stage3_instances.csv` | 540 | an RQ1 instance (60 circuits, nine reset states) | RQ1 |
| `stage3_hazard.csv` | 6480 | an RQ1 instance and one ABC retiming command or chain (`kind`, `command`), checked by `dsec` in 300 s | RQ1, Fig. 2 |
| `stage3_yosys.csv` | 1620 | an RQ1 instance and one of three Yosys flows | RQ1 |
| `stage3_bounded_chains.csv`, `stage3_bounded_verif.csv` | 480, 1440 | chains of `dretime -m` and `dretime`, and their SEC runs | RQ2 (register-bounded chains) |
| `recheck_comb.csv` | 2781 | a `dc2` certificate of the first run, re-checked with the final checker | RQ4 |
| `stage4_mutation.csv` | 8000 | a mutated certificate (`kind`, `verdict`; `followup`: `dsec` on the circuit of an accepted mutant) | RQ5 |
| `stage4_drat.csv` | 30 | a certificate checked with and without DRAT-trim | RQ4 |
| `SUMMARY.md`, `fig*.png` | | the report that the run prints (working report, not the paper's figures) | |
| `run.log`, `run_second.log` | | console output of the first and the second run | |
| `*.csv.run1` | | the file as written by the first run, before the second run replaced rows | see README, "How the published numbers were produced" |
| `stage2_egraph.csv.run2` | | `stage2_egraph.csv` before the redo of the last step of 29 results | see README, Section 9 |

### `stage2_egraph.csv`: configurations (`ruleset`)

| value | configuration |
|---|---|
| `comb+retime+ind` | main configuration: 23 rules, inductive merges, three rounds, certified `dc2` after every round |
| `comb+retime+ind|P1`, `|P0.85`, `|P0.7` | main configuration with a clock-period bound in the last round |
| `comb` | the 12 combinational rules only |
| `comb+retime` | all 23 rules, no inductive merges |
| `abl:ind+dc2, no saturation`, `abl:no retiming rules`, `abl:1 round`, `abl:no dc2 between rounds` | ablations |
| `abl:no retiming rules|P0.85`, `|P0.7` | ablation of the register rules under a bound |
| `comb+retime@abc` | saturation started from the result of an ABC flow |
| `comb+retime_agnostic` | reset-agnostic rule set (RQ5; 60 instances) |
| `seed:2`, `seed:3` | other CP-SAT seeds (20 instances) |
| `ovh:no history` | saturation without recording the merge history (overhead measurement) |

### `stage2_egraph.csv`: column groups

| columns | meaning |
|---|---|
| `status` | `OK`, or `EXTRACT_FAIL` if extraction returned no circuit (bound infeasible or not decided in time) |
| `eg_*` | saturation of the last round: e-nodes before and after, iterations, time, stop reason |
| `audit_*` | search for false merges by simulation from reset (RQ5) |
| `period`, `orig_depth`, `out_depth` | bound T used, AND depth L of the circuit entering the last round, AND depth of the extraction |
| `ex_*` | CP-SAT extraction of the last round (`ex_status`: `OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, `UNKNOWN`) |
| `raw_*`, `dc2_*` | metrics of the extracted circuit and of the final result after `dc2` |
| `verify`, `verify_time` | reference verdict on the final result (`dsec`, then `pdr`) |
| `sec_dsec`, `sec_pdr`, `sec_dprove` and `*_time` | the three SEC engines, 600 s each (RQ4) |
| `cert_*` | certificate of the last round: verdict of the checker, checking time, steps, bytes, reason of a rejection |
| `dc2_certified` | verdict on the certificate of the final `dc2` step |
| `r0_ind_*`, `r1_ind_*`, `ind_*` | inductive invariant of rounds 1, 2 and 3: status, pairs, time |
| `rounds`, `total_time`, `path` | rounds run, wall time of the run, result file under `work/` |
| `final_step`, `rounds_path`, `final_dc2_check_time` | `cleanup+dc2` for runs as run; `dc2 from checker circuit` for the 29 results whose last step was redone (`scripts/final_redo.py`), with the files of their rounds and the checking time of the new final `dc2` certificate |

## `results/big/`, `results/pabl/`

The files written by the second run before they were merged into `results/full/`: the nine large designs
(`big`) and the bound-meeting ablation without register rules (`pabl`).
`scripts/merge_results.py` merges them; applied to the `*.csv.run1` files it reproduces `results/full/` row for row (for `stage2_egraph.csv`: its version `stage2_egraph.csv.run2`, before the redo of the last step).

## `results/wsens/` (register cost)

`stage2_egraph.csv`: 960 SeqCert runs (register cost 1, 3, 4.25, 5.67; without a bound and with the 0.7x bound).
`wsens_table.csv` and `WSENS.md`: the summary used for the register-cost table of the extended version. Both are written by `scripts/wsens_summary.py`; its row `3 (paper run)` is computed from `results/full` and was recomputed after the redo of the last step (the other rows did not change).

## `results/recheck/` (rerun of all SEC-undecided items)

| file | content |
|---|---|
| `recheck_items.csv` | the 104 undecided items (33 chains, 29 register-bounded chains, 42 certified results) with their original verdicts |
| `recheck_runs.csv` | the 312 reruns (three engines per item) with wall time, CPU time and their ratio |
| `load.csv` | load average of the machine during the rerun, one sample per 30 s |
| `RECHECK.md` | summary; `orig_host` values `server1`, `server2` are anonymized machine names |

## `results/link/` (link certificates)

`full_link_cert.csv` (1311 rows) and `wsens_link_cert.csv` (659 rows): one row per accepted result certificate.

| column | meaning |
|---|---|
| `status` | `OK`: linked by certificates alone and the chain ends in the published result; `EMIT_FAIL`: the emitter found no link certificate (`reason`) |
| `identical_before` | the circuit written by the checker and the input of the final `dc2` step were already identical |
| `flipped`, `dropped_registers`, `merged_registers` | registers rewritten, removed and merged by ABC's cleanup |
| `level` | how the link was found: `rules` (rules only), `registers` / `signals` (with an invariant of register outputs / of all signals), `normal form` (both circuits linked to a common reduced circuit) |
| `invariant_pairs`, `link_ind_steps` | pairs of the invariant in the certificate; steps that use them |
| `link_verdict`, `link_check_time`, `link_steps`, `link_rule_steps`, `link_bytes` | the checker on the link certificate |
| `link2_verdict`, `link2_check_time` | the checker on the second link certificate (normal form only) |
| `w_identical_to_dc2_input`, `comb_verdict`, `comb_check_time` | whether the existing `dc2` certificate applies (`EXISTING`, `IDENTICAL`) or was checked again (`ACCEPT`) |
| `final_identical` | the circuit at the end of the chain is identical to the published result |

`full_LINK.md`, `wsens_LINK.md`: summaries; `run.log`: console output.

## `results/final/` (redo of the last step)

`final_redo.csv` (29 rows): the redone results, with the columns that replace those of `stage2_egraph.csv`
(`redo_status`, `chain_closed`: the resynthesis certificate starts from exactly the circuit the checker wrote).
`FINAL_REDO.md`: old and new values side by side; `run.log`: console output.
