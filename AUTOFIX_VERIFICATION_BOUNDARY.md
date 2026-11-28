# AutoFix verification boundary — 2026-11-28

Scope: existing exact-content repair and conditional rollback only. No new
repair type, provider call, production activation or permission bypass.

Three new regression scenarios reproduced a false-success boundary: a later edit
during successful independent verification could still return `applied`; a later
edit during rollback verification could return `rolled_back`; and a disconnect
after public rollback verification could escape the final resource check.
All three failed before the correction.

When the independent verifier is configured, the engine now reads the authorized
resource again after it returns and compares the complete snapshot against the
write or rollback receipt. A changed revision preserves the later editor's work
and requires intervention. A disconnected final rollback read remains unverified.
The durable outcome prevents automatic replay. Approval and verified backup
requirements are unchanged.

Local targeted validation: 59 tests passed, including the three regressions,
production flow, explicit approval, backup, diagnosis and recovery review.
An additional real WordPress regression exercises a native later edit during
verification, retained backup and replay protection in the isolated CI fixture.
Its CI outcome must be checked separately; this report does not claim that local
fixture tests prove real WordPress execution or physical host recovery.

The previously completed isolated WordPress pilot is preserved, not rerun.
No customer identifiers, infrastructure details, credentials or Ping URLs are
included in this report. Work stays on `filip-guard-development`.
