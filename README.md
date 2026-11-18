<div align="center">

# SeqCert

### Proof-Carrying Sequential Synthesis: Reset-Aware Retiming and Resynthesis via Equality Saturation

*Every synthesized circuit ships with a certificate that an independent checker replays to prove it equivalent to its input from reset.*

![status](https://img.shields.io/badge/status-anonymous%20submission-8a8a8a)
![hardware](https://img.shields.io/badge/hardware-CPU%20only-2b6cb0)
![results](https://img.shields.io/badge/certified%20results-1295%20%2F%201295-2f855a)
![numbers](https://img.shields.io/badge/paper%20numbers-134%20assertions%20%2B%2096%20figure%20checks-6b46c1)

</div>

---

> ### 📄 Reviewers: please read the extended version
>
> **[`paper/SeqCert_extended_version.pdf`](paper/SeqCert_extended_version.pdf)** (19 pages) is the submitted paper followed by six appendices.
> Pages 1 to 7 are the submission; the appendices add what six pages cannot hold:
>
> | Appendix | Content |
> |---|---|
> | **A. Proofs** | Full proofs of every lemma, theorem and proposition of the paper, plus three results that the paper states only in running text: Proposition 3 (arbitrary merges and the input circuit), Lemma 3 (certified resynthesis) and Proposition 4 (correctness of the extraction encoding) |
> | **B. Rule Library** | All 23 rewrite rules and the seven reset-agnostic ones, each with the outcome of its validity check |
> | **C. Reproducing the Experiments** | Benchmarks, reset states, metrics, SEC engines, the seven ABC flows, all parameters and tool versions, and the runs |
> | **D. RQ1 and RQ2 in Detail** | Per-command and per-chain tables; the rerun of every SEC-undecided item on an idle machine |
> | **E. RQ3 in Detail** | All configurations and ablations, clock-period bounds, register costs, run time |
> | **F. RQ4 and RQ5 in Detail** | Certificate sizes and checking times, DRAT, mutation testing, the reset-agnostic rule set |
>
> Every table and every number of the appendices, and every number quoted in the six-page paper, is computed from the
> result files of this repository by one script ([`analysis/gen_appendix.py`](analysis/gen_appendix.py)).

---

## Contents

1. [Overview](#1-overview)
2. [Repository layout](#2-repository-layout)
3. [Three ways to check our claims](#3-three-ways-to-check-our-claims)
4. [Installation](#4-installation)
5. [Level 1: recompute every number of the paper (minutes, no tools to build)](#5-level-1-recompute-every-number-of-the-paper)
6. [Level 2: run the tool chain and check certificates yourself](#6-level-2-run-the-tool-chain-and-check-certificates-yourself)
7. [Level 3: repeat all experiments](#7-level-3-repeat-all-experiments)
8. [From a claim in the paper to its evidence](#8-from-a-claim-in-the-paper-to-its-evidence)
9. [The certificate checker](#9-the-certificate-checker)
10. [Checks of the theory](#10-checks-of-the-theory)
11. [How the published numbers were produced](#11-how-the-published-numbers-were-produced)
12. [Known limitations of this artifact](#12-known-limitations-of-this-artifact)

---

## 1. Overview

Retiming interleaved with resynthesis can silently change the behavior of a circuit from reset, and sequential
equivalence checking afterward does not always terminate. SeqCert performs both transformations inside an e-graph
whose e-classes denote Boolean streams from reset, and turns the merge history of the e-graph into a certificate.

```
                    +---------------- untrusted ----------------+        +------ trusted ------+
 input circuit ---> | inductive   --> equality    --> guarded   | -----> | certificate checker | ---> certified circuit
 (AIG + reset)      | invariant R     saturation      extraction|  cert  | scripts/certcheck.py|      (equivalent
                    | induct.py       seqegg (egg)    CP-SAT    |  JSON  | + SAT solver        |       from reset)
                    +-------------------------------------------+        +---------------------+
                              ^                                                    |
                              +------ ABC dc2 (certified separately) <-------------+      three rounds
```

| Component | File | Role |
|---|---|---|
| E-graph engine | [`seqegg/src/main.rs`](seqegg/src/main.rs) | Equality saturation with the 23 reset-aware rules, records the merge history |
| Rule validation | [`scripts/check_rules.py`](scripts/check_rules.py) | The D+1 propositional checks of Lemma 2 for every rule, by enumeration |
| Inductive invariant | [`scripts/induct.py`](scripts/induct.py) | Signal correspondence from reset (step S4) |
| Extraction | [`scripts/extract.py`](scripts/extract.py) | Minimum-cost guarded extraction with CP-SAT, optional clock-period bound |
| Certificate emitter | [`scripts/certify.py`](scripts/certify.py) | Orders the merge record into a certificate (untrusted) |
| **Certificate checker** | [`scripts/certcheck.py`](scripts/certcheck.py) | **The trusted base. Shares no code with the engine, the extractor or ABC** |
| Experiments | [`scripts/stage1.py`](scripts/stage1.py) to [`scripts/mutate.py`](scripts/mutate.py) | ABC baselines, SEC, SeqCert runs, reset hazards, mutation testing, DRAT |

## 2. Repository layout

```
.
├── paper/SeqCert_extended_version.pdf   the paper with appendices A to F  <-- start here
├── README.md
├── setup.sh                 builds ABC and the engine, creates the Python environment, fetches the benchmarks
├── run_all.sh               one configuration end to end (--smoke | --quick | --full)
├── run_second.sh            second run of the paper (nine large designs, ablation under a bound)
├── run_wsens.sh             register-cost sensitivity
├── run_sec_recheck.sh       rerun of every SEC-undecided item on an idle machine
├── run_link.sh              link certificates for the last step of every certificate chain
├── run_final_redo.sh        redo of the last step where no link certificate was found
├── reproduce_paper.sh       all run scripts above plus the analysis, in order
├── config/                  smoke.json, quick.json, full.json (the paper): every parameter of every stage
├── scripts/                 the pipeline (Python); certcheck.py is the independent checker
├── seqegg/                  the e-graph engine (Rust, egg 0.9.5; Cargo.lock pins all crates)
├── lib/generic.genlib       the generic gate library behind "mapped area" and "mapped delay"
├── results/                 the result files behind every number of the paper (CSV, 12 MB)
│   ├── full/                first and second run, merged
│   ├── big/, pabl/          the second run before merging
│   ├── wsens/               register-cost sensitivity
│   ├── recheck/             rerun of the SEC-undecided items
│   ├── link/                link certificates
│   └── final/               redone last steps
├── analysis/
│   ├── gen_appendix.py      every table and number of the paper, with 134 assertions
│   ├── verify_figures.py    independent recomputation of everything shown in Fig. 2 and Fig. 3 (96 checks)
│   ├── figures/             scripts of Fig. 2 and Fig. 3, source of Fig. 1
│   ├── expected/            the generated tables and numbers exactly as typeset in the paper
│   └── make_all.sh          runs all of the above
├── examples/s27/            a complete certified run on a small circuit, with a demo script
├── theory_checks/           brute-force and fuzz checks of the lemmas and theorems
└── docs/
    ├── DATA.md              data dictionary of all result files
    └── PROVENANCE.md        for each table and number: source file, filter and definition
```

## 3. Three ways to check our claims

| Level | What you verify | Needs | Time |
|---|---|---|---|
| **1. Numbers** | Every number, table and data figure of the paper follows from the shipped result files | Python 3 with pandas and matplotlib | about 1 minute |
| **2. Tool** | The tool chain builds and runs; certificates are accepted by the independent checker; tampered certificates are rejected; the theory checks pass | Linux, a C and a Rust compiler, network access for the setup | `examples/` in seconds after the setup; smoke configuration in about 45 minutes on 2 cores |
| **3. Experiments** | All experiments of the paper, from the benchmark files to the tables | a many-core server | several days, see [Section 7](#7-level-3-repeat-all-experiments) |

## 4. Installation

Requirements: Linux x86-64, `git`, `gcc`, `g++`, `make`, `curl`, `unzip`, Python 3.9 or newer with `venv`.
A Rust toolchain is installed by `setup.sh` (user-local, via rustup) if `cargo` is missing.
Yosys is optional but needed for the 14 IWLS 2005 designs and the three Yosys flows of RQ1
(`sudo apt install yosys`; the release was tested with Yosys 0.33).

```bash
sudo apt-get install -y build-essential git curl unzip python3 python3-venv yosys   # Ubuntu / Debian
bash setup.sh                                                                        # idempotent
```

`setup.sh` pins everything it downloads:

| Dependency | Version | How it is pinned |
|---|---|---|
| ABC | commit `0d3399a` | `git checkout` of the commit, built from source |
| egg | 0.9.5 | `seqegg/Cargo.lock`, `cargo build --locked` |
| OR-Tools (CP-SAT) | 9.15.6755 | `requirements.txt` |
| PySAT | 1.9.dev21 (Glucose 4, CaDiCaL 1.5.3) | `requirements.txt` |
| DRAT-trim | commit `2e3b2dc` | `git checkout`, built from source (`SKIP_DRAT=1` skips it) |
| ISCAS89 and ITC99 circuits | LogicBenchmarks release 1.0.2 | SHA-256 of the archive |
| IWLS 2005 designs | hdl-benchmarks commit `10c3fb5` | `git checkout`, converted by `scripts/iwls_convert.sh` |
| NanGate 45 nm library | typical corner | SHA-256 of the Liberty file |

Disk: about 3 GB for the tools and benchmarks; the full experiments keep every e-graph and certificate under `work/`, so plan
for a large scratch disk.

## 5. Level 1: recompute every number of the paper

This level needs no synthesis tool, only Python:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt     # skip if setup.sh has run
bash analysis/make_all.sh
```

Expected output:

```
== tables and numbers (every number quoted in the paper is asserted)
  103 tables/macros; 145 assertions, all ok
  all generated files are identical to the ones typeset in the paper (analysis/expected)
== figures
== independent check of every number and data set in the figures
96 checks, all ok
```

What happens:

* `analysis/gen_appendix.py` reads `results/` and writes the 13 tables of the appendices (`tab_*.tex`), the 90 numbers
  used in their prose (`numbers.tex`) and `PROVENANCE.md`. It then **re-derives the numbers quoted in the six-page paper
  and asserts each of them** (for example 295 of 540 corrupted instances, 7.5% undecided chains, +0.2% against the ABC
  ceiling on 114 instances, 29.3% and 35.0% under the tightest bound, 1295 accepted certificates, 42 results without SEC
  verdict, 6338 of 7248 mutants rejected). A failed assertion stops the script.
* The generated files are compared byte for byte with `analysis/expected/`, the files typeset in the extended version.
* `analysis/figures/fig_*.py` redraw Fig. 2 and Fig. 3 from the same files.
* `analysis/verify_figures.py` recomputes every bar, cell, point and printed number of both figures with separate code
  and compares it with the plotted data and with the text inside the figure PDFs.

[`docs/PROVENANCE.md`](docs/PROVENANCE.md) lists, for each table and each number, the file, the filter and the definition.
[`docs/DATA.md`](docs/DATA.md) explains every result file and column.

## 6. Level 2: run the tool chain and check certificates yourself

### 6.1 A certified run in your hands (`examples/s27/`)

The folder holds a complete three-round run of the main configuration on ISCAS89 s27: the input circuit, the certificate
of every round, the certificate of every `dc2` step and the final circuit.

```bash
bash examples/s27/demo.sh
```

```
1. Certificate chain: s27.aig -> round 1 -> dc2 -> round 2 -> dc2 -> round 3 -> dc2 -> result.aig

  round1.cert.json   ACCEPT   10794 steps, checked in 0.139 s
                     its input circuit is the circuit of the previous step: True
                     the dc2 step starts from the circuit the checker just wrote: True
  round1.dc2.json    ACCEPT   resynthesis step, checked in 0.014 s
  ...
  result.aig is the circuit written by the checker for the last dc2 step: True
  s27.aig: 3 registers, 8 AND vertices   result.aig: 3 registers, 7 AND vertices

2. Tampered copies of round1.cert.json

  wrong reset state  REJECT   step 27~5: not the definition of latch 0
  renamed rule       REJECT   step 9~36: rule absorb does not match
  false merge        REJECT   step 0~1: rule absorb does not match
  swapped e-node     REJECT   choice 30: child class has no chosen node

DEMO: PASS
```

The run was produced with the parameters of the paper by

```bash
.venv/bin/python scripts/seqcert_run.py work/bench/iscas89-s27__zero.aig <out dir>     # any sequential AIGER file works
```

and reproduces the row of this instance in `results/full/stage2_egraph.csv` (3 registers, 7 AND vertices,
mapped area 21.0, 31757 certificate steps over the three rounds).
`scripts/seqcert_run.py` runs SeqCert on any sequential AIGER file with a defined reset state
(`--bound 0.7` adds the clock-period bound of the last round) and keeps every certificate.

Part 1 replays the chain with the checker and tests that each certificate starts from the circuit of the step before.
Part 2 tampers with a certificate in four ways (a different reset state of the input circuit, another rule name for a
merge, an injected false merge, another selected e-node) and prints the reason of each rejection.
To check a single certificate by hand:

```bash
.venv/bin/python scripts/certcheck.py <certificate.json> [<certified.aig>]    # exit code 0 = accepted
DRAT_TRIM=third_party/drat-trim/drat-trim .venv/bin/python scripts/certcheck.py <certificate.json>   # verify every UNSAT answer
```

### 6.2 The rule library

```bash
.venv/bin/python scripts/check_rules.py
```

prints the D+1 checks of Lemma 2 for all 23 rules (all valid) and for the seven reset-agnostic rules (three invalid,
with a counterexample each), and confirms that the rule library inside the checker is identical to that of the engine.

### 6.3 The smoke configuration

```bash
bash run_all.sh --smoke        # seven tiny circuits, all stages; about 45 minutes on 2 cores
```

It runs every stage of the paper on seven tiny circuits (ABC flows and SEC, SeqCert in all configurations, reset
hazards, Yosys flows, mutation testing, DRAT) and ends with `CHECK: PASS`. The report is `results/smoke/SUMMARY.md`.
`bash run_all.sh` (the `quick` configuration) does the same on 37 small and medium circuits.

### 6.4 The theory checks

```bash
bash theory_checks/run_all.sh
```

See [Section 10](#10-checks-of-the-theory).

## 7. Level 3: repeat all experiments

```bash
JOBS=<cores minus 4> nohup bash reproduce_paper.sh > reproduce_launcher.log 2>&1 &
```

runs, in this order:

| Step | Script | What it produces | Our wall time |
|---|---|---|---|
| 1 | `run_all.sh --full` | All stages on 60 circuits: benchmarks, rule check, ABC flows and chains with SEC (RQ2, ceiling), SeqCert in all configurations (RQ3, RQ4, RQ5), reset hazards on 540 instances (RQ1), Yosys flows, mutation testing, DRAT | 30.5 h at 120 jobs |
| 2 | `run_second.sh` | The nine large designs again (see [Section 11](#11-how-the-published-numbers-were-produced)), the ablation without register rules under a bound, re-check of all `dc2` certificates, summary | 45.3 h at 60 jobs |
| 3 | `run_wsens.sh` | Register costs 1, 3, 4.25 and 5.67 on 120 instances, with and without the 0.7x bound | 23.6 h at 112 jobs |
| 4 | `run_sec_recheck.sh` | `dsec`, `pdr` and `dprove` (600 s each) again on all 104 SEC-undecided items, on an idle machine | 1.0 h at 50 jobs |
| 5 | `run_link.sh` | Link certificates for the last step of every certificate chain (Section 9) | 2.8 h at 16 jobs |
| 6 | `run_final_redo.sh`, `scripts/merge_final.py` | Redo of the last step of the results that step 5 could not link (Section 9), merged into `results/full` | 1.2 h at 16 jobs |
| 7 | `analysis/make_all.sh` | Tables, numbers and figures | 1 min |

Cost and determinism:

* **Hardware.** CPU only. We used two-CPU AMD EPYC servers; a SeqCert run uses 8 CP-SAT workers, ABC and SEC jobs
  one thread each. `JOBS` sets the number of concurrent single-thread jobs (default: all cores).
* **Limits.** 600 s per SEC engine, 300 s per extraction (600 s under a bound), 120 s per saturation, 3600 s for the
  inductive invariant and for checking a certificate. All limits are in `config/full.json`.
* **What is deterministic.** Benchmarks, reset states (seeded by `seed` in the configuration and the circuit name),
  rule checks, ABC flows, verdicts of the checker.
* **What is not.** Results under a time limit depend on the machine and its load: which SEC runs time out, and the
  extraction that multi-threaded CP-SAT returns within its limit. Expect areas within a few percent of ours (the paper
  reports a median variation of 1.35% across CP-SAT seeds) and the same qualitative outcomes. Soundness claims do not
  depend on timing: every certificate that the checker accepts is a proof.
* **Resuming.** Each stage writes its own CSV files; a stage that was interrupted is run again by calling its script,
  for example `.venv/bin/python scripts/stage2.py --config full --jobs 60`.

## 8. From a claim in the paper to its evidence

| Claim (paper) | Result files | Recomputed by |
|---|---|---|
| RQ1: 295 of 540 instances corrupted, 45 circuits, 61 with the fastest result corrupted (Fig. 2) | `results/full/stage3_hazard.csv`, `stage3_instances.csv`, `stage3_yosys.csv` | `gen_appendix.py` (table "RQ1 per command"), `verify_figures.py` |
| RQ2: 33 of 441 chains (7.5%) undecided; 29 of 360 register-bounded chains (8.1%) | `stage1_chains.csv`, `stage1_verif.csv`, `stage3_bounded_*.csv` | `gen_appendix.py` (table "RQ2 per number of rounds") |
| RQ2: no undecided item becomes decided on an idle machine | `results/recheck/*` | `gen_appendix.py` (table "Rerun") |
| ABC ceiling of seven verified flows | `stage1_qor.csv` | `gen_appendix.py` (table "seven ABC flows") |
| RQ3: area, registers, delay; +0.2% against the ceiling on 114 instances, below on 42 (Fig. 3a) | `stage2_egraph.csv` (`ruleset == comb+retime+ind`), `stage1_qor.csv` | `gen_appendix.py` (table "configurations") |
| RQ3: clock-period bounds, 44 instances at 0.7x, 29.3% and 35.0% against 27.8% and 31.5% (Fig. 3b, 3c) | `stage2_egraph.csv` (`ruleset` ending in `|P1`, `|P0.85`, `|P0.7`) | `gen_appendix.py` (table "clock-period bounds") |
| RQ3: ablations, seeds, register costs, run time | `stage2_egraph.csv`, `results/wsens/` | `gen_appendix.py` (tables "configurations", "register cost", "wall time") |
| RQ4: 1295 result certificates and 2781 `dc2` certificates accepted; checking times; 42 results without SEC verdict (Fig. 3d, 3e) | `stage2_egraph.csv` (`cert_*`, `sec_*`), `recheck_comb.csv` | `gen_appendix.py` (table "certificate checking") |
| RQ4: DRAT | `stage4_drat.csv` | `gen_appendix.py` |
| RQ5: reset-agnostic rules, 56 of 60 e-graphs with false merges, 34 corrupted results, all rejected (Fig. 3f) | `stage2_egraph.csv` (`ruleset == comb+retime_agnostic`) | `gen_appendix.py` (table "reset-agnostic rule set") |
| RQ5: 6338 of 7248 mutants rejected, 910 accepted and all equivalent | `stage4_mutation.csv` | `gen_appendix.py` (table "mutants") |
| Sec. II: all 23 rules pass Lemma 2, three of seven reset-agnostic rules fail | `rules_check.txt` | `scripts/check_rules.py` |
| Theorems 1 to 3, Lemmas 1 to 3, Propositions 1 to 4 | Appendix A of the extended version | proofs; sanity checks in `theory_checks/` |

## 9. The certificate checker

`scripts/certcheck.py` is a single file with no dependency on the rest of the repository except a SAT solver (PySAT).
Its header documents the certificate format; in short, a certificate is a JSON object with

| Field | Content |
|---|---|
| `circuit` | the input circuit (inputs, registers with initial values and next-state literals, AND gates, outputs) |
| `table` | numbered e-nodes; an entry refers only to smaller numbers; a placeholder per register cuts the cycles |
| `steps` | merges `[i, j, reason]`; the reason is a rule name, `latch:k` (definition of register k) or `ind:k` (pair k of the invariant) |
| `invariant` | pairs of literals of the input circuit claimed equal in every clock cycle |
| `choice` | the extraction: one selected e-node per used e-class |

The checker rebuilds the input circuit from the table, matches every rule step structurally against its own rule
library, proves the invariant inductive with two SAT queries, recomputes congruence closure itself, and checks that the
extraction is complete and guarded. A second certificate kind (`"kind": "comb"`) certifies a combinational
resynthesis step of an external tool such as ABC `dc2`. Soundness is Theorem 3 and Lemma 3 of the extended version.

### How a run chains its certificates

Every round is certified, and the next round starts from the circuit that the checker wrote, after a certified `dc2`
step (`scripts/stage2.py`, function `run_one`). After the last round, the extracted circuit is passed through ABC
`strash; scleanup` before its certified `dc2` step. ABC thereby rewrites a register with initial value 1 as a register
with initial value 0 between two inverters, removes registers that its ternary simulation finds constant or that have
equal inputs, and simplifies the gates that become trivial. So the circuit written by the checker for the last round and
the circuit from which the final `dc2` certificate starts differ in structure. The run compared the two with `dsec`
(column `cert_same_as_output` in `stage2_egraph.csv.run2`: equivalent for 1310 of the 1311 accepted result
certificates, one timeout on b19).

**Link certificates** (`scripts/link_cert.py`, `run_link.sh`) close this last link with the checker alone. For each
accepted result certificate, the script emits an ordinary certificate, in the same format and with the same rule
library, whose input is the circuit written by the checker and whose extraction is the input of the final `dc2` step.
Its steps are register definitions, rule instances (`not-r1`, `dneg`, `comm`, `zero`, `one`, `idem`, `contra`,
`r0-c0`) and, where ABC removed registers, the pairs of an inductive invariant that the checker proves itself. Where
ABC kept two registers that the invariant proves equal, both circuits are linked to a common reduced circuit by two such
certificates and a resynthesis certificate. The emitter is untrusted; the unchanged checker decides.

| | accepted result certificates | last step linked by certificates | last step redone (`final_redo.py`) |
|---|---|---|---|
| the 1295 results of the paper (reset-aware rules) | 1295 | **1266** | **29** |
| of which the main configuration | 120 | 119 | 1 (b19, all-zero reset state) |
| of which under a clock-period bound | 303 | 301 | 2 |
| of which without SEC verdict | 42 | 40 | 2 (s13207, two ablation runs) |
| register-cost runs (`results/wsens`, not redone) | 659 | 650 | 0 (9 unlinked, last link by `dsec`) |

In every linked case the chain ends in a circuit identical to the published result. For the 29 results the emitter
could not link (the checker rejected none), **the final step was redone** from the circuit written by the checker,
without ABC's cleanup (`scripts/final_redo.py`, `run_final_redo.sh`, merged by `scripts/merge_final.py`): ABC `dc2`
with a resynthesis certificate, then the same measurements and SEC runs as in a normal run. All 29 resynthesis
certificates are accepted, and their reference verdicts and SEC outcomes are unchanged. **The paper reports the redone
results, so every one of the 1295 results is certified end to end by the checker.** In `results/full/stage2_egraph.csv`
the column `final_step` marks them (`dc2 from checker circuit`), `rounds_path` points to the files of their rounds, and
the previous version of the file is kept as `stage2_egraph.csv.run2`.

On the largest designs the redone results keep registers that ABC's cleanup had removed (b19, all-zero reset state,
main configuration: 5993 registers instead of 2900, mapped area 227481 instead of 99669, against an ABC ceiling of
232719). The paper's geometric means move accordingly (area -36.3% instead of -36.7%, registers -22.4% instead of
-22.9%); the extended version, Appendix F, "The last step of a run", gives the details.
Per-result details: `results/link/full_link_cert.csv`, `results/final/final_redo.csv`, `results/final/FINAL_REDO.md`.
`examples/s27/demo.py` prints each link of a chain.

## 10. Checks of the theory

The proofs are in Appendix A of the extended version. The scripts below are not proofs; they test each statement on
many small instances, where everything can be enumerated, and they test the implemented checker against an exact
decision procedure.

| Script | Statement | Method |
|---|---|---|
| `lemma1_bruteforce.py` | Lemma 1 (unique semantics) | Random small circuits: exactly one solution if guarded; unguarded examples with none or several |
| `scripts/check_rules.py` | Lemma 2 (deciding stream validity) | Enumeration of all variable prefixes for every rule |
| `thm1_bruteforce.py` | Theorem 1, Proposition 3 | Random e-graphs under steps S1 to S4: exactly one model after sound merges, at most one after arbitrary merges |
| `thm2_bruteforce.py` | Theorem 2, Proposition 1 | All extractions of small e-graphs: every guarded one is equivalent; unguarded ones are classified |
| `thm3_fuzz.py` | Theorem 3 | Random certificates for random circuits fed to the real checker; every accepted one is compared with its input by exact traversal of the product machine |
| `lemma3_fuzz.py` | Lemma 3 | The same for resynthesis certificates |

`bash theory_checks/run_all.sh` runs all of them in under a minute and ends with `THEORY CHECKS: PASS`.

## 11. How the published numbers were produced

We state this in full so that the result files can be read correctly (extended version, Appendix C, "Runs").

1. **First run.** `run_all.sh --full` on all 60 circuits, with a limit of 600 s for the inductive invariant.
2. **Second run.** On nine large designs (b17, b18, b19, ac97_ctrl, ethernet, mem_ctrl, pci, tv80, wb_conmax) that
   limit left no inductive merges. `run_second.sh` ran these nine again in all experiments with the limits now in
   `config/full.json` (3600 s, with the correspondence of register outputs as a fallback), added the bound-meeting runs
   without register rules, and re-checked all `dc2` certificates of the first run with the final checker.
   Its results replace those of the first run for the nine designs.
   The files of the first run are kept as `results/full/*.csv.run1`, the files of the second run as `results/big/` and
   `results/pabl/`; `scripts/merge_results.py` applied to them yields `results/full/stage2_egraph.csv.run2` and the
   other files of `results/full/` row for row.
3. **Register costs** (`run_wsens.sh`), the **rerun of SEC-undecided items** (`run_sec_recheck.sh`) and the
   **link certificates** (`run_link.sh`) followed. The link step was run three times while its emitter was improved;
   every run used the same unchanged checker, and `results/link/` holds the last one.
4. **Redo of the last step** (`run_final_redo.sh`) for the 29 results that the link step could not close, merged by
   `scripts/merge_final.py` into `results/full/stage2_egraph.csv` (previous version: `stage2_egraph.csv.run2`).

The code in this repository is the final code. A fresh `run_all.sh --full` therefore already uses the final limits and
the final checker for all circuits, and `run_second.sh` then repeats the nine designs and adds the remaining experiments.

## 12. Known limitations of this artifact

* **Certificates of the full runs are not shipped.** The e-graphs and certificates of the paper's runs are too large
  for a repository. The repository ships their measurements (`cert_*` columns), one complete example (`examples/s27/`) and
  the code that regenerates them. Paths in the CSV files point into `work/`, which the run scripts create.
* **Time limits.** See "What is not deterministic" in [Section 7](#7-level-3-repeat-all-experiments).
* **Figures.** Fig. 2 and Fig. 3 are redrawn from the data with the same content; text placement can differ by a
  fraction of a point between versions of the plotting libraries. Fig. 1 is a hand-drawn diagram
  (`analysis/figures/tikz/fig_overview.tex`).
* **Yosys.** Only RQ1's three Yosys flows and the conversion of the IWLS 2005 designs depend on it; without Yosys the
  run covers the 46 ISCAS89 and ITC99 circuits.
* **Anonymity.** Machine names, user names and absolute paths were removed from logs and result files
  (`server1`, `server2`, `server3` stand for the machines); no value was changed.
