# Perlimen identifiers

Use Perlimen in new product text, documentation and interfaces. The canonical repository is `fbialogrecki/perlimen`. The two retired infrastructure repositories are archived.

Keep existing identifiers when changing them would disconnect data, clients or credentials:

- `perlimen_lite` is the production Python entrypoint and PostgreSQL database. The `lite_*` roles and `PERLIMEN_LITE_*` settings also serve the modular backend.
- `THRESHOLD_*`, `X-Threshold-*`, existing cookies, role and credential names have deployed consumers. Migrate producers and consumers together after verifying rollback.
- Historical user and system identities remain reserved. Keep the existing technical board slug for the same reason.

The last complete pre-retirement source snapshot is commit `6d8043f`. Historical instructions are for recovery only. Never use them to restart a second production stack or connector.
