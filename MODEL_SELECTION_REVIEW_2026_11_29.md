# AI selection review and experiment diagnosis — 2026-11-29

Read against the owner's latest COMPANY_MISSION.md, AI_MODEL_EVALUATION.md and ARCHITECTURE_PRINCIPLES.md at 7a983f9. This is a technical recommendation before any new model acquisition or inference, not authorization or a measured winner. Public documentation was consulted; no authenticated Groq account, API key or model endpoint was used. No model downloaded.

## Recommendation

Prioritize the approved Groq GPT-OSS 120B versus 20B comparison, conditional on confirming the actual account's Free plan, model availability, exact organization quotas and privacy controls. Hosted inference avoids the Oracle RAM limit. Start with 120B as the stronger published coding/reasoning candidate, but select using the owner's 30-case repair and commercial criteria, not size. A larger model can use more reasoning tokens, exhaust the free allocation sooner or fail the repair contract. No production winner can be selected yet.

Retain the specified local Qwen3.5 9B and Qwen2.5-Coder 14B alternatives for a separately authorized disposable CI experiment. Do not spend time downloading them merely to prove the transport. Both need a reviewed runtime/model profile; neither is currently admitted by the narrow local provider allowlist. Provider independence is already reflected in the stable generate interface, but the actual investigator admission is still local-only. The existing Advisor Groq adapter is fixed to qwen/qwen3.8-27b, not GPT-OSS; it disables reasoning and caps output/time at 1600 tokens/20 seconds. It must not be presented as an already compatible GPT-OSS investigator. Reusing the cloud Advisor transport is not sufficient authorization to send repair source to Groq; shared budget admission, reasoning/output handling and safe telemetry must be connected and tested first.

## Evidence and compatibility

| Candidate | Evidence / role | Actual resource and feasibility limit |
|---|---|---|
| GPT-OSS 120B, hosted Groq | Publisher reports SWE-bench Verified 62.4 and Aider Polyglot 44.4 at high reasoning. Apache 2.0 plus usage policy. First approved candidate. | Provider supplies model memory/compute; local client does not need 120B weights. Free API quota, admission and privacy remain gates. |
| GPT-OSS 20B, hosted Groq | Same publisher table: SWE-bench Verified 60.7, Aider Polyglot 34.2 at high reasoning. Strong approved comparator; local FILIP effectiveness unknown. | Same published free rate limits; actual token use and latency may differ. Local deployment advertised within 16GB is not proof of comfortable CPU CI performance with OS and sandbox overhead. |
| Qwen3.5 9B, local | Modern reasoning candidate, Apache 2.0. No directly comparable FILIP result. | Ollama currently exposes multiple representations: a Q4_K_M variant listed at 6.6GB and another representation at 7.6GB. Pin exact variant/digest, not a moving tag. Total RAM exceeds download size; short text-only context and measured runtime headroom required. |
| Qwen2.5-Coder 14B, local | Code-specialized generation, reasoning and repair; Apache 2.0. Do not attribute the 32B model's Aider score to 14B. | Published Q4_K_M package 9.0GB, 14.8B parameters. CPU latency and total RAM unmeasured here; substantially more constrained than 9B on 16GB CI. |
| Qwen3.8 27B, research-only alternative | Newly listed in Groq's public free table. Publisher reports SWE-bench Pro 61.7 and Terminal Bench 2.1 73.0, with its own harness/settings. | Potentially relevant hosted competitor, not added to the approved initial evaluation and not called. Pro is not Verified: these numbers cannot rank it directly against GPT-OSS. Account support, terms, protocol and authorization still need review before inclusion. |
| MiMo-V2.6-Distill-Qwen-9B, research-only alternative | Publisher matched comparison improves Qwen3.5-9B SWE Pro avg@3 from 32.0 to 44.6, Verified avg@3 from 60.0 to 61.1, Terminal Bench avg@1 from 27.0 to 37.1. | Worth considering if the approved local pair disappoints. These are publisher results, not reproduced quantized CPU/FILIP results; no acquisition or shortlist change authorized. |
| Devstral Small 2 24B / Qwen3-Coder 30B | Specialized software-engineering agents; Devstral publisher reports 68.0 SWE Verified. Qwen30B activates only 3.3B parameters. | Default Ollama packages approximately 15GB/19GB respectively. They leave insufficient comfortable RAM/disk headroom on standard 16GB CI. MoE active parameters do not remove the need to store all weights. Not current local recommendations; this is not proof every lower quantization is impossible. |

Publisher benchmarks have different harnesses, reasoning budgets and metrics. They motivate a shortlist, not a cross-vendor accuracy ranking or proof of unknown-defect repair. Quantization can change results. No token/s or CPU latency is claimed without measurement. Oracle remains untouched; its previously confirmed 6GB RAM/1 OCPU makes these larger local profiles inappropriate for the present deployment. Standard public GitHub Linux CI is documented as free with 4 CPUs, 16GB RAM and 14GB SSD. The previous experiment's 8GB cgroup was a deliberate smaller admission limit, not the physical runner specification. CI is an ephemeral testing environment, not free persistent customer inference hosting.

## Free quota is not unlimited commercial capacity

Groq's public table currently lists both approved GPT-OSS models at 30 RPM, 1,000 RPD, 8,000 TPM and 200,000 TPD. Its documentation says organization limits may differ and apply across organization traffic. These are public reference values, not confirmation of this account. Do not sum two model allowances without proof of independently available quotas. The model context window does not override a smaller token rate allowance.

After real authorized calibration, calculate daily bounds from the minimum of request/day and token/day allowances, also respecting minute limits, input/output sublimits if configured, and existing usage. Reserve operational headroom. Illustrative arithmetic only: at four calls and 20,000 total tokens per incident, 20% reserve leaves at most eight incidents/day under a 200,000 TPD allowance, even though request/day capacity is much larger. Median and p95 measured consumption must be reported separately; no estimate of thousands of paying subscriptions is justified from this example. Ordinary monitoring remains AI-free; quota exhaustion must defer safely, without paid fallback or unchecked repair. No billing activation.

Groq documents default non-retention of inference content, with possible reliability/abuse logging for up to 30 days; all customers may enable Zero Data Retention. We have not confirmed the account settings. This is not an unconditional assertion that no data is retained. Current experiments must remain synthetic only; real-client data would require a separate lawful and authorized handling decision.

## What actually failed previously

Authoritative local evidence: REAL_AI_RESULT_2026_11_29.md, reports/local_ai_2026_11_29.json, actual inference workflow 46247456643 at d66d3f4.

1. Installation/protocol preparation had our own integration faults: omitted existing HOME and use of an outdated manifest representation. These were corrected; verified official Ollama and Qwen3:0.6b then actually ran. Those setup faults do not explain the final inference failure.
2. Final inference: three fresh synthetic source instances, five admitted attempts, zero candidates evaluated, two contract-rejected cases and one abstention after repeated reproduction. Result: 0/3 independently validated autonomous repairs. Forced AI rollback was not exercised because no candidate reached application.
3. Raw rejected responses and precise validation reasons were not retained. We cannot retrospectively prove whether they were contradictory JSON, another response-contract violation or a substantive reasoning error. Seeded source reconstruction cannot reconstruct a stochastic model response. Do not claim these results prove the model cannot code, or blame everything on JSON.
4. The actual inference profile disabled thinking, capped context at 8192, output at 1600 tokens and model time at 20 seconds. It was a small transport experiment, not a fair high-quality coding evaluation. No timeout was recorded in the final case summaries; timeout is a concern, not an observed explanation.
5. Conditional schema constraints and safe rejection codes were improved after that run, with unit coverage only. The resumed stage additionally stops identical probe evidence before another model call. None of these fixes has been revalidated through real model inference. The old one-shot authorization is consumed and the acquisition workflow disabled.

The appropriate next real experiment is the owner's frozen comparative protocol, with source/hidden checks withheld, separate evaluator, negative cases retained, explicit request/token ceilings and actual commercial metrics. Do not silently repeat Qwen3:0.6b. Completion requires separate approval for the exact model calls or downloads; this report grants none.

## Primary sources checked 2026-11-29

- https://deploymentsafety.openai.com/gpt-oss/full-evaluations
- https://help.openai.com/en/articles/11870455-openai-open-weight-models-gpt-oss
- https://console.groq.com/docs/rate-limits
- https://console.groq.com/docs/your-data
- https://huggingface.co/Qwen/Qwen3.5-9B
- https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct
- https://ollama.com/library/qwen3.5:9b
- https://ollama.com/library/qwen2.5-coder:14b
- https://huggingface.co/Qwen/Qwen3.8-27B/blob/main/README.md
- https://huggingface.co/XiaomiMiMo/MiMo-V2.6-Distill-Qwen-9B
- https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512
- https://ollama.com/library/devstral-small-2
- https://ollama.com/library/qwen3-coder
- https://docs.github.com/en/actions/reference/runners/github-hosted-runners
