# Actual disposable file-permission repair

The existing isolated-data adapter file now includes a permission-only adapter for a fixed synthetic fixture.env in an explicitly marked, owner-private .test laboratory. It changes real file mode with fchmod; it never rewrites file content, invokes a shell, changes ownership or targets arbitrary paths. Executable/unsafe modes and unapproved permission widening are rejected. Widening for rollback requires the exact receipt from this adapter's own preceding write.

The common engine provides explicit exact-plan approval, encrypted readback-verified metadata backup, revision guards, post-write checks and rollback. The resource backup is mode plus file-content digest, not a copy of the environment file bytes. That narrow scope is intentional: permission recovery must not restore old file contents over legitimate new data.

Nine local tests passed across permissions and prior JSON/SQLite adapters. Four new tests demonstrate actual 0644-to-0600 repair without content writes, recovery of original mode after failed verification, preservation of a legitimate intervening content edit with rollback conflict, and rejection of unapproved widening/symlinks. FD inode/path checks and cooperative file locking are used; arbitrary hostile host rename races are detected as unknown/conflict rather than promised atomic recovery.

No live systemd, cron, service or customer filesystem was changed. This advances the approved environment-repair work; it does not complete arbitrary host administration. No model download, external provider or paid service was used. Main and production remain untouched.
