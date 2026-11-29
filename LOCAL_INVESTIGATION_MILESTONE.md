# Authorized local investigation loop

The existing bounded loop now supports the existing exact Ollama local adapter, explicitly opted in with trusted admission. It can reproduce, request allowlisted probes, generate/revise candidates, run isolated public checks and stop at independent acceptance. Proposal acceptance grants no write or approval authority. Cloud-provider selection is not added.

LocalInvestigationAdmission reuses an existing advisor ledger and shared daily counters. It creates no replacement budget. Reservations are atomic, scope-bound, retained across restart and never repeated for an identical request even after expiration. Unknown provider attempts retain both spent budget and their in-flight hold; known responses release only the temporary hold. Provider/model/purpose bind the digest. No raw prompts, code or credentials are written to the ledger. Missing/corrupt ledgers fail closed.

37 focused tests passed, including six new admission/loop tests for duplicate concurrency, restart after uncertain inference, global budget, authorization, fake provider rejection and two-call probe/candidate iteration. Model responses are mocked in these tests: they prove the control flow, NOT fresh inference or autonomous repair quality.

No Ollama binary or model is installed in this executor. No model was downloaded or remotely called. A real autonomous unknown-defect demonstration therefore remains unvalidated. The existing external provider restrictions, explicit repair approval, verified backup and conditional application stay unchanged. Main/production unchanged, paid services and external model/SMTP/B2 calls zero.

The autonomous loop additionally requires the exact persistent LocalInvestigationAdmission type bound to the same provider instance. An arbitrary truthy callback cannot replace the retained ledger. One additional negative test verifies both bypass attempts are rejected.
