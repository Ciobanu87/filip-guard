# Functional browser repair laboratory

Nine fixed, authored defective/corrected documents cover WEB-001 through WEB-009 in the existing 100-scenario catalogue: Unicode form submission, retry after failed booking request, keyboard navigation, obscured booking confirmation, mobile grid, HTTP error handling for synthetic orders, unsafe HTML insertion, duplicate rendering and subdirectory assets.

The dedicated Playwright CI job executes the laboratory in a disposable container with network disabled, read-only root filesystem, no writable host mount, dropped capabilities, no-new-privileges, a nonroot user and bounded memory/CPU/process/temp storage. Requests are intercepted inside the browser and fulfilled only from fixed synthetic fixtures. No real booking, order, payment or external endpoint is contacted.

Each case must fail before correction, pass public and separate independent browser checks before proposal, reject missing explicit approval, use common-engine encrypted backup/readback and conditional file update, then pass post-write and follow-up browser checks. A forced failure separately checks original-code rollback. Captured authored candidates do not establish autonomous AI generation. This runner is for fixed reviewed fixture documents, not arbitrary customer/model-supplied browser code.

Local syntax checks passed. This executor has no working Chromium binary or Docker, so runtime browser validation is pending the new CI job; none of these nine cases should be counted as repaired until that job succeeds. The job installs test dependencies and uses public CI; it does not activate a paid service or production deployment.
