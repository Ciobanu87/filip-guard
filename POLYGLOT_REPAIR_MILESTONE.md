# Disposable multi-language repair milestone

The common engine now accepts explicitly scoped Python, JavaScript and PHP lab resources. Generated code runs under language-specific namespace, filesystem, syscall, time and resource restrictions. Missing runtimes never fall back to host execution.

## Observed locally

- 18 executable fixtures authored within a catalogue of 100 planned scenarios.
- 14 reproduced defects repaired and independently checked: 8 Python and 6 JavaScript. Encrypted backup readback and post-write checks passed for each.
- Four PHP cases explicitly unavailable locally; no PHP success claimed before required CI execution.
- Forced post-write verification failure restored original code in Python and JavaScript, with verified encrypted backup. PHP recovery remains subject to CI.
- Six JavaScript isolation checks passed. Three PHP isolation checks require installed PHP; dedicated CI treats missing PHP as failure.
- 23 common-engine and benchmark-contract tests passed locally.

Cases include form validation, hotel nights across calendar boundaries, discounts, pagination, UTF-8 integration hashing, cache duration, SQL sort allowlisting, safe redirect validation, HTML escaping, shipping thresholds, JSON integration encoding, guest counts and session expiry.

## Measurement limits

Candidates were authored by the assistant from defective source, behavior contracts and public examples before holdout execution, then captured as hash-bound review responses. Replaying these is not fresh autonomous AI inference. Holdout assertions remain outside candidate execution and generation requests. The catalogue is not 100 demonstrated repairs. Pure function fixtures do not establish complete checkout, booking or production platform compatibility.

Backups use encrypted bytes with an ephemeral external-store fixture, not a new B2 call. Labs are disposable and require explicit fixture approval. No real site, production service, main branch or credentials were modified. No paid service or external model invocation was used. AutoFix self-repair remains deferred.

Run `python tests/maintenance_100/run.py` for local truthful availability; required CI adds `--require-all-runtimes` and must demonstrate all eighteen cases plus three forced recoveries.
