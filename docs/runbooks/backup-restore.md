# Public monolith backup and recovery

The NUC writes PostgreSQL and media together to the dedicated, root-only Borg 1 repository
`/mnt/backup/borg/perlimen-public`. It is **unencrypted and local**. Physical disk access
allows reading the contents. Losing the NUC and this disk together loses the backups.
Keep separate BWS recovery access. The archive contains no deployment credentials.

## Check the latest backup

```bash
systemctl list-timers perlimen-public-backup.timer
sudo systemctl show perlimen-public-backup.service -p Result -p ExecMainExitTimestamp
sudo /usr/bin/python3 -I -B /usr/local/libexec/perlimen-public-backup.py --age
sudo /usr/bin/python3 -I -B /usr/local/libexec/perlimen-public-backup.py --verify
```

`--age` rejects missing or incomplete archive names, future dates and backups older than
30 hours. Also check the last service result. A new archive can exist even if its drill
failed. `--verify` repeats the age check, verifies Borg data and restores the latest
archive without reading live PostgreSQL, loading production credentials or pruning.

The drill uses the local PostgreSQL 17 Alpine image with no pulls, networking, host
mounts or port bindings. A non-root PostgreSQL process listens only on a private Unix
socket. Login roles have no passwords. The container has a read-only root and a
512 MiB tmpfs, and expires after 15 minutes even if interrupted. Database dumps and
individual blobs are limited to 512 MiB each. Anonymous files in `/run` hold the dump
and at most one blob. Review capacity before raising limits. A failed drill stops
retention cleanup and requires investigation.

The drill checks the release marker, four schemas, migration versions, table counts,
ownership, runtime access and media names, permissions and sizes against the restored
database. New backups include a `ledger.json` recorded in the same PostgreSQL snapshot.
Older archives still get the checks above but lack a source ledger for comparison.
An archive with zero media files cannot demonstrate recovery of nonempty media.

## Install reviewed updates

The backup service runs trusted system Python independently of application releases.
On Fedora install `python3-psycopg3`, `libpq`, Borg 1 and Podman. Check the backup mount,
root ownership and mode 0700 on the repository. Only during initial provisioning of an
absent target, create it with `sudo borg init --encryption=none /mnt/backup/borg/perlimen-public`.
Keep the local image aligned with the database unit. Install from a reviewed checkout.

```bash
sudo /usr/bin/python3 -I -B -c 'import psycopg'
sudo podman image exists docker.io/library/postgres:17-alpine
sudo install -o root -g root -m 0644 ops/public_backup.py /usr/local/libexec/perlimen-public-backup.py
sudo install -o root -g root -m 0644 ops/systemd/perlimen-public-backup.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start perlimen-public-backup.service
sudo systemctl enable --now perlimen-public-backup.timer
```

The existing timer runs at 03:15 local time with catch-up after downtime. The job
exports a read-only PostgreSQL snapshot for `pg_dump`, reflinks immutable media with
Btrfs and checks the inventory. Writes continue. A changed release or inconsistent
file set fails the capture. Successful restore verification precedes pruning and
compaction. Only `public-*` in this repository has the 14-day retention policy.
Failures retry after five minutes, limited to three starts per hour.

## Recovery

Obtain explicit approval before a live recovery. Keep existing data intact and restore
a trusted archive to a new private location. Check the chosen archive with Borg and
use `borg extract` as root inside a new mode-0700 directory. Recover the exact revision
from `release` and matching [credentials](public-credentials.md). Create an isolated,
empty PostgreSQL 17 instance with `lite_bootstrap`, the eight
`lite_{users,social,events,media}_{migration,runtime}` login roles and no
`perlimen_lite` database. Run
`pg_restore --exit-on-error --create -U lite_bootstrap -d postgres database.dump`
only against that isolated target. Verify all four Alembic heads, ownership and ACLs.
Restore the paired `media/` with owner `perlimen-public`, directory mode 0700 and file
mode 0600. Reconcile erasures since the snapshot before resuming service. Verify the
candidate with matching code, readiness checks and media reads before switching over.
Never restore over a running database or mix media and database snapshots.

## Separate host backups

The legacy host Borg repository `/mnt/backup/borg/nuc` has independent retention
(7 daily, 4 weekly, 6 monthly per family). The user cron runs
`~/bin/nuc-backup-daily.sh` Monday through Saturday at 05:17. The root
`nuc-backup-weekly.timer` runs the weekly host job on Sundays at 05:37. Inspect
`systemctl cat nuc-backup-weekly.service` for the installed path and
`~/.local/state/nuc-backup/` for logs. Keep old archives for historical recovery.
The retired cluster restore gate stays disabled. Host archives may retain older
cluster data beyond the public repository's retention period. They do not prove
recovery of the public monolith.
