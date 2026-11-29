# Real local AI validation path — prepared, not yet inferred

The existing Ollama adapter can use a locally installed qwen3:0.6b or qwen3:1.7b on CPU. It sends inference only to the fixed loopback service, never to Groq or another cloud model. The validator does not install, pull or download anything. No real AI inference was performed in this stage.

## Implemented evaluation

`tests/local_model_execution/run.py` accepts a reviewed synthetic Python fixture and a separate independent-check file. Local inference and disposable repair have separate explicit flags. An existing shared usage ledger is mandatory; it is never initialized/reset by the evaluator. The expected measured lab profile must match the interpreter, SQLite version and configuration digest.

The connected pipeline performs reproduction, bounded local investigation/probes/revision, namespace-isolated public and hidden tests, exact proposal approval, verified encrypted resource backup, compare-and-swap, independent post-write verification, rollback on failure and follow-up checks. Hidden checks are never sent to the model. The lab adapter cannot target real resources. Console reports omit source, patches, credentials and raw provider errors.

11 focused control tests and two actual namespace/application integration tests passed locally. Both integration tests mock model generation explicitly: one applies a candidate through actual sandbox checks and backup/write verification; the other rejects an overfit candidate before any application. These are pipeline evidence, not fresh autonomous AI repair evidence.

## Remaining prerequisite

This executor has no installed Ollama runtime or model weights. Real validation requires a separately provided local model installation, or approval for a one-time runtime/weights download to an isolated CPU laboratory. No API key, subscription or paid inference endpoint is needed by this design. Downloading software/weights is distinct from sending incident data to external inference, but has not been performed under the current external-call restriction.

A future approved installation must verify official provenance, model/runtime versions and integrity, keep external inference disabled, impose CPU/RAM/time limits and use synthetic data. Zero monetary cost depends on using already available hardware/free public CI capacity; this document does not authorize spending, changing Oracle or enabling production. Actual model quality and hardware suitability are unmeasured and must not be guaranteed.

Example after that prerequisite is met:

```
python tests/local_model_execution/run.py --fixture reviewed-synthetic.json --independent-checks holdout.json --existing-ledger retained-advisor.sqlite --authorize-local-inference --approve-disposable-repair
```

Without local-inference approval the evaluator returns held without contacting the model. Missing ledger/profile/sandbox also holds. Unknown inference remains spent and cannot be blindly repeated. Main, production, real sites, Groq, SMTP and B2 remain untouched.
