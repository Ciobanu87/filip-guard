# Package integration evidence — 2026-12-02

Source under test: `11c2e38841a56040752b6d381bfd7e2f6d842121`, exclusively `filip-guard-development`. This report records implemented behavior and its demonstrated boundary; it does not close the original 15 blocked catalogue scenarios automatically.

## Implemented corrections

- `package_stream_backup.py`: bounded 1 MiB frames, short-read/short-write handling, fragmented input coalescing, strict receipts, authenticated termination, private no-overwrite restoration. New archives use AES-256-GCM and a per-archive HKDF key; legacy v1 archives remain readable. Maximum plaintext archive: 536,870,912 bytes (512 MiB).
- `package_external_backup.py`: reuses `VerifiedExternalBackups`, existing scoped object stores and `ProcessS3ObjectStore`; uploads bounded 8 MiB ciphertext objects with an encrypted manifest. A persistent journal retains transfer intent, uncertain outcomes and the original key identifier. Backup completion requires downloading, decrypting and independently validating the stored package. Uncertain transfers do not silently retry.
- `package_directory_adapter.py`: platform-independent complete-directory adapter, canonical USTAR, bounded inventory and expansion, rejection of links/special entries/PAX metadata, private snapshot before validation, file and directory mode preservation, cooperating lock and compare-and-swap. Linux same-filesystem atomic directory exchange is required; unsupported environments fail closed. Candidate and backup admission check available disk space before work.
- WordPress package flow now uses the existing `CommonAutoFix` engine. The real Streamlit approval component is integrated into the application and authenticated site workspace. A trusted operator context must bind the candidate, owner, session and isolated `.test` origin. Ownership is rechecked at each authorization phase and existing repair capacity is reused. Production rejects package-context configuration; the default UI remains disabled without a validated operator context.
- The general suite no longer discovers the identical streaming test twice. Practical CI defaults to all five WP/Woo cases, including interrupted requests before remote commit; dependency path triggers include the package, engine, UI and backup implementations. No code commit in this work used `[skip ci]`.

## Practical evidence

See `reports/package-integration-final-20261202.json` for exact job URLs, source hash, timing and memory measurements.

At source commit `11c2e38`: 1,503 general tests, 57 WordPress/MySQL tests, 27 WooCommerce tests, 12 infrastructure tests and all five selected practical cases passed. The large-package job also passed its three separate stream, external-object and directory-recovery probes. Main workflow: https://github.com/Ciobanu87/filip-guard/actions/runs/46938220618 . Practical workflow: https://github.com/Ciobanu87/filip-guard/actions/runs/46938220712 . These are separate suites, not a claimed count of unique customer repair scenarios.

1. A full 512 MiB binary stream was encrypted, restored and SHA-256 verified under a 384 MiB address-space cap. The same size passed the bounded external-backup protocol with filesystem objects, and separately with real MinIO/S3 over TLS through the existing process worker.
2. The generic directory AutoFix probe used a 536,850,432-byte binary asset, leaving TAR overhead within the 512 MiB archive budget. It executed approval, encrypted verified backup, complete-directory application, deliberately failing independent verification, full rollback and replay prevention. New synthetic order data outside the package survived. This is a generic directory proof, not a 512 MiB remote WordPress deployment.
3. WordPress/MySQL used official Hello Dolly 1.6 and 1.7.2 source packages pinned to revisions `ac5013cf6a46f29b789e53723992f48b236550c4` and `65323b98f9f5f40a4288616823bb3d5a3d9679a7`. Both files were included. The actual Streamlit AppTest prepared a proposal, kept Apply disabled until explicit approval, applied via CommonAutoFix, independently checked WordPress behavior and retained the result across rerenders without a second approval. The separate forced-rollback case preserved a post created after backup. This does not claim that version 1.6 contains a demonstrated vulnerability.
4. Three WooCommerce cases exercised actual synthetic Woo orders and a contract-defined local HTTP service: lost acknowledgment plus service restart and duplicate suppression; interruption before remote commit followed by a retry with the same idempotency key; source rollback preserving synthetic orders. These validate the correction associated with `390c1ad` locally, not a commercial payment provider's exactly-once behavior.

## Resource and operational limits

- Streaming avoids loading a 512 MiB package into application memory. Reported RSS is per measured process, not total server memory including MySQL, PHP, S3 and subprocesses. No Oracle ARM benchmark or multi-customer capacity claim was performed.
- Backup admission reserves at least five maximum archives plus 256 MiB (2.75 GiB) for the worst cohosted staging/storage profile. Candidate ingestion reserves two maximum archives plus 128 MiB (1.125 GiB). Private staging must have adequate disk and share a filesystem with the target for atomic exchange.
- Package profiles allow at most 4,096 files, 4,096 directories, 8,192 inventory entries, 240-character paths and a 1,000,000-byte content manifest. The archive budget includes TAR overhead. Unsupported formats or larger metadata are rejected, not claimed supported.
- Restored/extracted working files and retained candidates are plaintext in private directories; external backup objects and manifests are encrypted. This report does not claim encrypted working files or secure erasure.
- The adapter repairs complete file packages. Arbitrary plugin database migrations, remote customer filesystem mutation, every plugin/platform and fresh unknown-defect AI discovery are not demonstrated by these tests. The generic adapter shares infrastructure with future authorized platform bindings; it does not establish a completed Magento or PrestaShop integration.
- Real S3 protocol validation used disposable MinIO/TLS. Existing B2 object-store compatibility was reused in code, but no B2 account call, provider billing operation or live-cloud recovery was performed. Real-provider credentials and an authorized isolated integration would be needed to demonstrate that boundary.
- `main`, production and Oracle were untouched. No AI inference, real payment provider or external SMTP calls were made. No paid services were enabled. The catalogue remains 85/100 pending scenario-specific evidence.

## Saved implementation

Integration foundation: `8087ca2646f15bc6180e6994a93a07aab82a8335`.
Resource admission and finalized product implementation: `b51032a336ef82625a83b854fc11bcbed4b523aa`.
Actual Streamlit/WordPress approval demonstration: `11c2e38841a56040752b6d381bfd7e2f6d842121`.
Intermediate commits retain the key-rotation, S3-worker, TAR, inventory, short-I/O and staging corrections in branch history.
