# Offline schema and fairness review

## Confirmed findings

The comparison sends SYSTEM and the reviewed synthetic request, with high
reasoning, hidden reasoning, 4096 completion tokens, temperature zero, no stream,
and the static SCHEMA under json_schema/strict:true. It does NOT send the separate
local_response_schema oneOf/probe/path enumeration grammar. Thus blaming oneOf
or local-only dynamic enumerations for this HTTP 400 is unsupported.

SCHEMA has an object root, all fields required, additionalProperties:false on
every object, elementary arrays/strings and a disposition enum. These match the
documented mandatory strict-mode requirements for both GPT-OSS models:
https://console.groq.com/docs/structured-outputs
No evidence proves minItems/maxItems/maxLength unsupported by Groq. Their removal
is a compatibility experiment, not an established repair for json_validate_failed.

Instructions specify whole-file replacement and evidence-bound hypotheses,
permitted probes and disposition relationships. SCHEMA alone does not encode
these relationships, current file hashes, probe IDs, or evidence IDs. The trusted
local validator already enforces them. It must remain authoritative and unchanged.
Another real mismatch is units: JSON Schema maxLength counts characters while
local _text counts UTF-8 bytes. For example, 201 euro signs satisfy a 600-character
schema bound but exceed the local 600-byte limit. This explains a possible LOCAL
rejection, not the observed provider HTTP 400. Do not equate the two.

## Offline candidate, not activated

test_comparison_schema_simplification.py constructs a detached provider schema
removing ONLY minItems/maxItems/minLength/maxLength. Keep types, field names,
required fields, enum, object closure and strict:true. Keep the existing local
validator, source/evidence/probe binding, credentials filter, approval, isolation,
backup/rollback, frozen corpus and scoring. Explicitly communicate the SAME limits
to both models if a future version is activated; never silently drop them from
instructions. No json_object downgrade, best-effort fallback or automatic retry.

Three new tests passed offline: recursive strict structural constraints; all 30
frozen cases with valid abstention and six adverse responses each (180 local
rejections); and the UTF-8/character boundary counterexample. These tests establish
retained validation protection on tested boundaries, not unchanged model behavior,
repair accuracy or actual provider compatibility. No AI/network call was made.
No live builder, prompt, schema, manifest or activation marker was changed.

## Comparability constraint and proposed decision

Changing a generation constraint can affect output distribution even when the
accepted semantic contract is unchanged. Therefore an offline test cannot prove
statistical equivalence of old and new model results.

For a future protocol v2, freeze one identical provider schema, prompt and profile
for BOTH models and version/hash each request/result. Preserve the existing 120B
repair, its original v1 request and independent verification. Preserve all six
charged attempts and the 20B v1 generation failure; never reset or refund them.
Never relabel the successful v1 result as v2, regenerate it, or combine unpaired
cross-version results into a single allegedly identical-protocol ranking.

If v2 is used only for the remaining 29 cases, both models receive those same 29
cases under identical v2 conditions; the original first case remains a separate
v1 record with one successful repair and one provider failure. A matched repair
ranking can cover the 29 complete v2 pairs, not falsely claim 30 complete pairs.
Keep the same criteria and all 30 case records; document the incomplete v1 pair.
The maximum remaining case-turn budget is 86/model (89 minus the first case's
three-turn ceiling), so even full usage is 6+2*86=178 <=182 total attempts.
This reduced matched sample is a material evaluation limitation requiring an
explicit decision before any live protocol migration, not an implemented change.

If all 30 complete pairs under one unchanged generation protocol are mandatory,
the constraints cannot be simultaneously satisfied by switching protocol after
one recorded result while forbidding its repetition. In that case keep v1 and
the contest held; investigate the provider rejection without pretending that
schema simplification has solved it. No qualification is repeated in either plan.

Current state: six attempts, one retained evaluated repair, continuation paused,
zero new inference, zero budget, main/production untouched.
