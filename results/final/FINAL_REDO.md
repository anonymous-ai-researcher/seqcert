# Final step redone from the checker's circuit

29 results; status: {'OK': 29}

| config | circuit | init | ruleset | dc2 cert | regs old/new | ANDs old/new | map area old/new | delay old/new | verify old/new | dsec/pdr/dprove old | new |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | iscas89-s13207 | rand | abl:1 round | ACCEPT | 271/271 | 729/726 | 1741.0/1777.0 | 17.7/20.2 | UNDECIDED/UNDECIDED | UNDECIDED/UNDECIDED/TIMEOUT | UNDECIDED/UNDECIDED/TIMEOUT |
| full | iscas89-s13207 | rand | comb+retime+ind|P0.7 | ACCEPT | 262/263 | 676/679 | 1675.0/1697.0 | 16.3/17.1 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas89-s13207 | rand | seed:3 | ACCEPT | 250/253 | 675/678 | 1651.0/1660.0 | 18.9/20.5 | UNDECIDED/UNDECIDED | UNDECIDED/UNDECIDED/TIMEOUT | UNDECIDED/UNDECIDED/TIMEOUT |
| full | iscas89-s15850 | zero | comb | ACCEPT | 464/516 | 2473/2712 | 5146.0/5634.0 | 59.6/68.5 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas89-s15850 | zero | comb+retime | ACCEPT | 464/515 | 2464/2696 | 5050.0/5472.0 | 61.4/65.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b13 | rand | comb | ACCEPT | 43/53 | 187/230 | 400.0/488.0 | 14.0/13.8 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b17 | rand | comb | ACCEPT | 1096/1414 | 18486/23587 | 33733.0/42379.0 | 166.7/167.8 | EQ/EQ | EQ/EQ/EQ | EQ/EQ/EQ |
| full | iscas99-b17 | rand | comb+retime | ACCEPT | 1095/1413 | 18524/23614 | 33655.0/42720.0 | 165.0/164.5 | EQ/EQ | EQ/EQ/EQ | EQ/EQ/EQ |
| full | iscas99-b17 | zero | comb+retime | ACCEPT | 648/1413 | 9278/23609 | 16830.0/43017.0 | 128.0/170.6 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b18 | rand | comb | ACCEPT | 2707/3270 | 53969/62237 | 104410.0/118197.0 | 168.8/173.5 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b18 | rand | comb+retime | ACCEPT | 2707/3270 | 53969/62237 | 104410.0/118197.0 | 168.8/173.5 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b18 | zero | comb | ACCEPT | 1142/3270 | 19493/62237 | 39060.0/118197.0 | 168.3/173.5 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b18 | zero | comb+retime | ACCEPT | 1142/3270 | 19493/62237 | 39060.0/118197.0 | 168.3/173.5 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | rand | abl:1 round | ACCEPT | 4480/5512 | 90780/99618 | 175167.0/190527.0 | 166.1/165.2 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | rand | abl:no dc2 between rounds | ACCEPT | 4477/5512 | 90778/99734 | 175001.0/190082.0 | 170.1/168.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | rand | comb | ACCEPT | 5148/6542 | 99161/124633 | 190189.0/237983.0 | 169.7/175.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | rand | comb+retime | ACCEPT | 5148/6542 | 99161/124633 | 190189.0/237983.0 | 169.7/175.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | abl:1 round | ACCEPT | 2285/6542 | 40245/124633 | 80623.0/237983.0 | 166.9/175.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | abl:ind+dc2, no saturation | ACCEPT | 3343/5993 | 67876/120064 | 135392.0/227189.0 | 174.9/175.4 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | abl:no dc2 between rounds | ACCEPT | 2285/6542 | 40304/124721 | 80825.0/238305.0 | 168.1/176.2 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | abl:no retiming rules | ACCEPT | 3343/5993 | 67876/120064 | 135392.0/227189.0 | 174.9/175.4 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | comb | ACCEPT | 2285/6542 | 40245/124633 | 80623.0/237983.0 | 166.9/175.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | comb+retime | ACCEPT | 2285/6542 | 40245/124633 | 80623.0/237983.0 | 166.9/175.3 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | comb+retime+ind | ACCEPT | 2900/5993 | 51079/120073 | 99669.0/227481.0 | 168.8/173.6 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iscas99-b19 | zero | comb+retime+ind|P1 | ACCEPT | 2900/5993 | 51079/120073 | 99669.0/227481.0 | 168.8/173.6 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iwls05-pci | rand | comb | ACCEPT | 3222/3229 | 19529/19570 | 37700.0/38066.0 | 349.9/313.1 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iwls05-pci | rand | comb+retime | ACCEPT | 3222/3229 | 19660/19696 | 37687.0/36835.0 | 345.2/296.8 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iwls05-pci | zero | comb | ACCEPT | 3220/3227 | 19528/19569 | 38015.0/38149.0 | 333.0/299.0 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |
| full | iwls05-pci | zero | comb+retime | ACCEPT | 3220/3227 | 19649/19678 | 37366.0/37188.0 | 326.8/297.2 | EQ/EQ | EQ/UNDECIDED/EQ | EQ/UNDECIDED/EQ |

Wall time 4195 s, 16 jobs.

CHECK: PASS
