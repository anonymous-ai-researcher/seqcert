# Link certificates (full)

Accepted result certificates: 1311. Status: {'OK': 1280, 'EMIT_FAIL': 31}.

- circuits of the checker and of the dc2 step already identical: 205
- results with at least one rewritten register: 1042
- results with registers removed by the cleanup: 62
- dc2 certificate re-checked from the circuit written for the link certificate: 6; existing one applies: 1251
- final circuit identical to the published result: 1280
- how the link was found: {'rules': 1222, 'registers': 29, 'normal form': 26, 'signals': 3}
- checking a link certificate: median 0.015 s, max 3.448 s

## Not closed

- iscas89-s13207 / rand / abl:1 round: EMIT_FAIL register 28 of the cleaned circuit is not congruent to register 28 of the certified one; normal form: A: register 28 of the cleaned circuit is not congruent to register 28 of the certified one
- iscas89-s13207 / rand / comb+retime+ind|P0.7: EMIT_FAIL register 101 of the cleaned circuit is not congruent to register 101 of the certified one; normal form: A: register 101 of the cleaned circuit is not congruent to register 101 of the certified one
- iscas89-s13207 / rand / seed:3: EMIT_FAIL register 93 of the cleaned circuit is not congruent to register 94 of the certified one; normal form: A: register 93 of the cleaned circuit is not congruent to register 94 of the certified one
- iscas89-s15850 / zero / comb: EMIT_FAIL register 1 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas89-s15850 / zero / comb+retime: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b13 / rand / comb: EMIT_FAIL two registers of the cleaned circuit fall into one e-class; normal form: B: register 6 of the cleaned circuit is not congruent to register 6 of the certified one
- iscas99-b17 / rand / comb: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 1 of the certified one
- iscas99-b17 / rand / comb+retime: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 2 of the certified one
- iscas99-b17 / zero / comb+retime: EMIT_FAIL register 1 of the cleaned circuit is not congruent to register 2 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b18 / rand / comb: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b18 / rand / comb+retime: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b18 / rand / comb+retime_agnostic: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b18 / zero / comb: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b18 / zero / comb+retime: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / rand / abl:1 round: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / rand / abl:no dc2 between rounds: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / rand / comb: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / rand / comb+retime: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / rand / comb+retime_agnostic: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / abl:1 round: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 1 of the certified one
- iscas99-b19 / zero / abl:ind+dc2, no saturation: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / abl:no dc2 between rounds: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / abl:no retiming rules: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / comb: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 1 of the certified one
- iscas99-b19 / zero / comb+retime: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 1 of the certified one
- iscas99-b19 / zero / comb+retime+ind: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / comb+retime+ind|P1: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iwls05-pci / rand / comb: EMIT_FAIL register 1 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: A: register 1 of the cleaned circuit is not congruent to register 1 of the certified one
- iwls05-pci / rand / comb+retime: EMIT_FAIL register 43 of the cleaned circuit is not congruent to register 43 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iwls05-pci / zero / comb: EMIT_FAIL register 1 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iwls05-pci / zero / comb+retime: EMIT_FAIL register 1 of the cleaned circuit is not congruent to register 1 of the certified one; normal form: B: register 0 of the cleaned circuit is not congruent to register 0 of the certified one

Wall time 6359 s, 16 jobs.

CHECK: 31 OPEN
