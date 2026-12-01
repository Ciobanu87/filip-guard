# Retained six-call incident

Owner-provided Oracle diagnostic: HTTP 400, http_error/http,
json_validate_failed/invalid_request_error for GPT-OSS 20B on commerce-booking-1.
GitHub run 46444076975 confirms the prior 120B candidate was independently
evaluated as repaired and persisted before this failure. All six attempts and
the successful evaluation remain preserved. No additional inference was made.

The submitted comparison contract already uses strict:true for both models,
all object fields required and additionalProperties:false. Groq documents
strict support for both models and asks for reproductions of unexpected 400s:
https://console.groq.com/docs/structured-outputs

Confirmed failure layer: provider rejection of generated JSON. The retained
allowlisted diagnostic does not identify which generated field/constraint failed;
the failed generation was not retained. Do not invent a local schema defect,
assume a quota problem, weaken strict validation, change one model's profile,
retry the failed call, or claim an offline proof of provider reliability.

Applied internal correction: on a held comparison the controller now retrieves
the already-retained diagnostic without inference and persists only fixed enum
fields and numeric HTTP status in the independent incident checkpoint. Private
headers, quota fields, provider message text and raw generations are excluded.
Failure to read the diagnostic leaves the incident held and cannot trigger retry.

New offline tests replay this exact HTTP error for BOTH model IDs, assert exactly
one send/connection and socket closure, retain the precise safe cause, and prove
unknown/private text cannot enter the public checkpoint. Two tests passed; zero
provider calls. This fixes incident visibility, NOT the external generator.

Recurrence remains possible for either model/case. Execution and continuation
remain held at 6/182. Main, production, corpus, scoring, strict schema, output
limits and all historical records are unchanged. Any proposed request-format
change needs a separate evidence-based comparison/fairness decision; no such
change or live resumption is included here.
