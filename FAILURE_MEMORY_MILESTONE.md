# Reviewed failure memory

RepairMemory now records reviewed failed candidates only after the actual common-engine journal reports independently verified rollback and current original content/backup readback still match. Pending, unknown, rollback-unverified and unreviewed operations are rejected. Failed experience has explicit validated-failure provenance and cannot be represented as successful reuse.

Existing tenant scoping, privacy review, abstract-only storage, exact compatibility tags, bounded lifetime and revocation apply. The investigator receives failure experience as untrusted reference text with outcome provenance; it gains no tool or repair authority. Context is advice, not a universal ban on superficially similar solutions. Unknown outcomes remain incidents, never verified learning.

37 focused tests passed across failure/success memory, investigation loop and retained local admission. Four new tests verify failure provenance, rejection of unverified recovery, privacy/current-state requirements, tenant/version compatibility, expiry and revocation. No real model, customer data, main/production changes or external service calls were used.
