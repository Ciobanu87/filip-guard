# Disposable configuration and database repair

Two lab adapters reuse CommonAutoFix approvals, verified encrypted backups, revision checks, post-write verification and rollback. JSON configuration accepts only bounded simple settings with an unchanged key set. SQLite settings are updated using fixed parameterized SQL; generated SQL is never executed. Both adapters require private disposable files and reserved .test origins.

Five local tests passed:
- Corrected a synthetic cache TTL in a JSON configuration and independently reread the file, preserving the checkout setting. Missing explicit approval was rejected.
- Corrected a disabled synthetic booking setting in a real disposable SQLite file.
- Forced independent verification failure and rolled back only the setting snapshot.
- Both database application and rollback preserved synthetic orders, reservations and payments inserted before approval, after approval and during verification. Whole-database restoration was not used.
- Rejected stale setting snapshots, changed key sets, unexpected database triggers and executable SQL candidates.

This demonstrates configuration/settings data repair, not arbitrary SQL migrations, production database recovery, or actual booking/payment integration. The synthetic ledger is a fixed protected table that the adapter does not update. A deployment adapter will require a separately reviewed production admission procedure; real-resource execution remains disabled in the common engine. No external provider, paid service, real site or production process was used.
