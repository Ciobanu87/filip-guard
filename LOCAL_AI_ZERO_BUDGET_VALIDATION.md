> Update 2026-11-29: the owner has now approved the one-time official runtime/model download exclusively in free CI. The active experiment is documented in REAL_LOCAL_AI_EXPERIMENT.md. Earlier approval-prerequisite text below is retained as historical preparation.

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

## Concrete proposed zero-cost execution after download approval

Use only a standard Linux GitHub-hosted runner on this public repository, exclusively the development branch. GitHub documents public standard-runner compute as free; larger/paid runners are excluded. Do not upload/cache model weights or container images as persistent artifacts. Oracle and production remain untouched.

Candidate model: the already supported local qwen3:0.6b. Its official library page currently lists a 523 MB Q4_K_M package and Apache-2.0 license. This is a download size, not a measured RAM requirement or quality guarantee. The runtime release/version/checksum and full model digest must be verified and recorded during the specifically approved installation; never execute a mutable remote installation script blindly.

Only the setup phase may contact approved official runtime/model distribution endpoints. After download, run daemon and evaluator in one private network namespace with loopback only, cloud disabled (OLLAMA_NO_CLOUD=1), no credentials and no external inference. Bind the daemon to 127.0.0.1:11434. Bound the lab to one model, one request at a time, 4 CPU threads, at most 8 GB RAM, 12 minutes and eight retained daily inference reservations. No larger runner, subscription, API key, SMTP or B2 is allowed. A small model may fail; record all failed/held cases rather than relaxing checks.

Required owner decision: authorize one-time retrieval of the official runtime and local model weights for this synthetic CI experiment. That authorization has not yet been supplied specifically; no such download or model execution was performed.

Primary references checked 2026-11-29:
- https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
- https://ollama.com/library/qwen3:0.6b
- https://docs.ollama.com/faq

The proposed CI experiment is one-shot, not scheduled or automatically repeated. Its synthetic-only ledger may be initialized once during approved fixture setup, then must be retained through process restarts/attempts; the evaluator itself never initializes or resets it. Production usage history must not be imported into public CI, deleted or reset. Report synthetic reservation counts before teardown. Any later independent experiment needs its own admitted scope and must not be represented as continuation of lost history.
