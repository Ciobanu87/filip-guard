# Common AutoFix and code repair — first isolated milestone

28 November 2026. Development only. No customer data, real credentials, host
identifiers or private infrastructure details are included in this report.

## What was implemented

`common_autofix.py` is a single-resource engine independent of WordPress resource
types. It reuses the existing ApprovalStore and VerifiedExternalBackups: explicit
session-bound exact-change approval, evidence/original-version binding, durable
claim before backup, encrypted external readback, one conditional write,
independent verification, post-verification reread and conditional rollback.
Lost replies and interrupted operations remain held; a later read is not proof
of who performed a write. Existing WordPress execution has not been replaced.

`code_investigator.py` reuses the existing provider contract and adds bounded
evidence-linked hypotheses, allowlisted probe requests and exact source-hash-bound
patch proposals. Unknown paths, invented evidence/probes, authority claims and
obvious credential patterns are rejected. These checks are not a general secret
scrubber: callers must provide reviewed synthetic/sanitized snapshots.

`isolated_code_adapter.py` changes only one file in a private disposable lab.
Candidate Python runs behind Linux user/network/mount/PID/IPC/UTS namespaces,
read-only runtime/source mounts, no capabilities, a syscall filter, bounded
16 MiB writable scratch, CPU/address-space/file/descriptor limits and a wall
deadline. There is no fallback to execution on the host. Isolation packages are
installed only in the disposable CI runner, never a production host.

`code_repair_lab.py` validates source freshness, authorizes before execution,
reproduces the failure and requires both public and independently retained checks
before a proposal can be approved. Test modules/expected results stay in the
trusted parent; candidate execution receives source plus function arguments.

## How corrections were generated — important distinction

Four new defective fixtures were authored separately from the patch generator.
No repair recipe or expected patch was supplied in the product code. The exported
requests contained only source, operator contracts and public reproduction
evidence. A separate ChatGPT agent generated candidate replacements from those
requests in this session; it was instructed not to read the independent checks.
Candidates were imported through the reviewed-response protocol, then actually
executed, applied, verified and rolled back in the isolated laboratory.

This is **supervised in-session AI patch generation with actual isolated repair**.
It is NOT proof of a standalone FILIP runtime independently invoking a model.
No local model was installed/available. No Groq or other new inference API was
called, no API key was read, and the retained AI budget was not reset/bypassed.
The exchange sets `inference_independently_attested=false` and
`autonomous_repair_demonstrated=false`; model claims cannot change those fields.

The saved `generated_responses.json` records the generated candidates as replay
evidence. It is benchmark data, not an engine lookup table. CI replay verifies
execution and safety contracts; it does not perform fresh inference or establish
that arbitrary future defects will be solved. "New" means newly authored for
this exercise, not an assertion about the model's entire training history.

## Demonstrated cases

| Newly authored defect | Observed diagnosis and correction | Isolated acceptance |
| --- | --- | --- |
| Shop cart runtime/type error | Text currency arithmetic replaced by exact decimal calculation with final half-up rounding | Public reproduction plus 4 independent tests |
| Hotel adjacent bookings rejected | Inclusive overlap changed to half-open interval overlap | 2 public plus 4 independent tests |
| Website text configuration incorrectly enables a feature | Explicit bool/text parsing and invalid-value rejection | 2 public plus 3 independent tests |
| Shop catalog SQL leaks other categories/unavailable stock | Parameterized category AND strictly positive stock | Public reproduction plus 2 independent tests |

All originals failed their reproduction. All generated candidates passed 6 public
and 13 independent test methods, including additional subcases. The common engine
then applied all four candidates, retained verified encrypted backups and verified
their independent acceptance after application.

Four further runs deliberately failed an independent postwrite health gate;
conditional rollback restored the exact original broken source and reproduced
its original failing behavior. This proves restoration, not that broken source
became healthy. A further actual file write with an injected lost reply remained
`outcome_unknown`, with no replay and read-only recovery evidence only.

A deliberately incomplete patch passing the public reproduction was rejected by
the independent preflight before approval, backup or target mutation. A stale
source and unauthorized actor were also rejected before candidate execution.

## Validation and review

- 19 new common-core tests: approval/identity/evidence binding, encrypted backup,
  corrupted readback, restart/replay, crashes, expiry/revocation, concurrency,
  malformed receipt, verification conflict and held recovery.
- 15 new investigator contract tests. Fixture providers are labeled as fixtures,
  never treated as real inference.
- 13 actual sandbox/integration tests under `tests/code_repair_execution/`:
  four repairs, four rollback runs, lost reply, overfit/stale candidate rejection,
  early authorization, host-file/environment isolation, denied network/fork,
  read-only mounts, aggregate scratch bound, deadline and unavailable isolation.
- Targeted existing WordPress/production regression and new core tests passed
  locally. Full CI must be checked at the published implementation commit.

Integration review found and corrected aggregate scratch growth, authorization
ordering before preflight, and concurrent use of the verification module proxy.

Run the sandbox group explicitly:

```
python tests/code_repair_execution/run.py
```

The separate CI job uses the installed trusted Python runtime and Ubuntu
isolation packages. Fast unit discovery does not silently substitute mocks for
these execution tests. Missing isolation fails this dedicated job, never skips.

## Limits and next boundary

- Single Python file, synthetic fixtures, ephemeral keys and an in-memory external
  ciphertext store. No real S3/B2, SMTP, Groq, WordPress or production deployment.
- This demonstrates functions used by shops/hotels/websites, not integration
  with an actual checkout, hotel booking system, PHP runtime or customer database.
- Test-selected return values are checked independently. Candidate echoes about
  input/database nonmutation are untrusted diagnostics from its own interpreter,
  not independent purity attestations. Host databases are never shared with it.
- The file adapter's lock protects cooperating lab writers. It is not atomic CAS
  against arbitrary external deployment tools editing the filesystem.
- Linux namespaces/seccomp and tests are not an external security certification;
  a production execution service needs its own reviewed isolation boundary.
- The current proposal handles one resource. Multi-file transactional deployment,
  real database repair and full-site backup are not claimed.
- Standalone model integration still needs an available, explicitly admitted
  provider using the retained global quota/credential protections. The existing
  website advice model is not silently repurposed as code execution authority.

The first engine/repair milestone is concrete; the fully autonomous unknown-code
investigation objective remains only partially demonstrated. Production stays
off, main is untouched, and no paid service/resource is enabled.
