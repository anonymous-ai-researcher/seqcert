# Register-weight sensitivity (w_reg)

All numeric rows were run together in results/wsens; '3 (paper run)' is the run quoted in the paper (results/full).
Columns after NEQ use only instances finished for every weight (120 without bound, 37 meeting 0.7x for every weight); 0.7x met counts all instances meeting the bound.

| w_reg | runs OK | cert. accepted | NEQ | area vs input | registers | delay | NanGate area | vs ABC ceiling (n, below) | 0.7x met | 0.7x paired: ours delay / area | ABC delay / area | NanGate ours delay / area | NanGate ABC delay / area |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 120/120 | 120 | 0 | -36.5% | -22.3% | -19.9% | -24.4% | +0.3% (114, 39) | 45 | -29.3% / -35.9% (n=34) | -28.7% / -32.0% | -27.3% / -13.9% | -21.7% / -8.3% |
| 3 | 120/120 | 120 | 0 | -36.7% | -22.8% | -19.2% | -24.6% | -0.0% (114, 44) | 48 | -31.5% / -36.3% (n=34) | -28.7% / -32.0% | -23.8% / -17.4% | -21.7% / -8.3% |
| 4.25 | 120/120 | 120 | 0 | -36.5% | -22.6% | -19.8% | -24.4% | +0.3% (114, 38) | 43 | -30.2% / -34.3% (n=34) | -28.7% / -32.0% | -26.8% / -15.1% | -21.7% / -8.3% |
| 5.67 | 120/120 | 120 | 0 | -36.6% | -22.9% | -19.1% | -24.7% | +0.3% (114, 41) | 43 | -30.2% / -36.1% (n=34) | -28.7% / -32.0% | -26.6% / -18.2% | -21.7% / -8.3% |
| 3 (paper run) | 120/120 | 120 | 0 | -36.3% | -22.4% | -19.5% | -24.2% | +0.2% (114, 42) | 44 | -30.1% / -35.5% (n=34) | -28.7% / -32.0% | -27.6% / -16.7% | -21.7% / -8.3% |

CHECK: PASS
