# Link certificates (wsens)

Accepted result certificates: 659. Status: {'OK': 650, 'EMIT_FAIL': 9}.

- circuits of the checker and of the dc2 step already identical: 21
- results with at least one rewritten register: 628
- results with registers removed by the cleanup: 4
- dc2 certificate re-checked from the circuit written for the link certificate: 0; existing one applies: 650
- final circuit identical to the published result: 650
- how the link was found: {'rules': 649, 'registers': 1}
- checking a link certificate: median 0.012 s, max 3.112 s

## Not closed

- iscas89-s13207 / rand / w_reg:1: EMIT_FAIL register 14 of the cleaned circuit is not congruent to register 14 of the certified one; normal form: A: register 14 of the cleaned circuit is not congruent to register 14 of the certified one
- iscas89-s13207 / rand / w_reg:1|P0.7: EMIT_FAIL register 21 of the cleaned circuit is not congruent to register 22 of the certified one; normal form: A: register 21 of the cleaned circuit is not congruent to register 22 of the certified one
- iscas89-s13207 / rand / w_reg:3: EMIT_FAIL register 11 of the cleaned circuit is not congruent to register 11 of the certified one; normal form: A: register 11 of the cleaned circuit is not congruent to register 11 of the certified one
- iscas89-s13207 / rand / w_reg:3|P0.7: EMIT_FAIL register 11 of the cleaned circuit is not congruent to register 11 of the certified one; normal form: A: register 11 of the cleaned circuit is not congruent to register 11 of the certified one
- iscas89-s13207 / rand / w_reg:5.67|P0.7: EMIT_FAIL register 58 of the cleaned circuit is not congruent to register 59 of the certified one; normal form: A: register 58 of the cleaned circuit is not congruent to register 59 of the certified one
- iscas99-b19 / zero / w_reg:1: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / w_reg:3: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / w_reg:4.25: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one
- iscas99-b19 / zero / w_reg:5.67: EMIT_FAIL register 0 of the cleaned circuit is not congruent to register 0 of the certified one; normal form: A: register 0 of the cleaned circuit is not congruent to register 0 of the certified one

Wall time 3821 s, 16 jobs.

CHECK: 9 OPEN
