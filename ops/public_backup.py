"""Capture the production PostgreSQL snapshot and its immutable media in Borg."""

import os
import stat
import subprocess as sp
import tempfile
from pathlib import Path

import psycopg

DISK = Path("/mnt/backup")
REPO = DISK / "borg/perlimen-public"
MEDIA = Path("/var/lib/perlimen-public/media")
DB = Path("/var/lib/containers/storage/volumes/perlimen-public-pg/_data")


def verify_media(root: Path, expected: dict[str, int]) -> None:
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise ValueError("Invalid media directory")
    actual = {}
    for blob in root.iterdir():
        info = blob.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError("Unexpected media entry")
        actual[blob.name] = info.st_size
    if actual != expected:
        raise ValueError("Media changed or incomplete; refusing unpaired archive")


def capture(stage: Path) -> None:
    password = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "PERLIMEN_LITE_BOOTSTRAP_PASSWORD"
    with psycopg.connect(
        hostaddr="127.0.0.1",
        port=25432,
        dbname="perlimen_lite",
        user="lite_bootstrap",
        password=password.read_text(),
        require_auth="scram-sha-256",
        connect_timeout=5,
    ) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        (snapshot,) = next(conn.execute("SELECT pg_export_snapshot()"))
        rows = conn.execute("""
            SELECT id || '.original', size_bytes FROM media.media_assets
            WHERE status = 'ready' AND deleted_at IS NULL
            UNION ALL
            SELECT d.asset_id || '.' || d.variant || '.webp', d.size_bytes
            FROM media.media_derivatives d JOIN media.media_assets a ON a.id = d.asset_id
            WHERE a.status = 'ready' AND a.deleted_at IS NULL
        """)
        expected: dict[str, int] = dict(rows.fetchall())
        # Btrfs clones isolate later unlinks. A racing upload/deletion must fail closed.
        sp.run(["cp", "-a", "--reflink=always", MEDIA, stage / "media"], check=True)
        verify_media(stage / "media", expected)
        with (stage / "database.dump").open("xb") as dump:
            sp.run(
                [
                    "podman",
                    "exec",
                    "perlimen-public-db",
                    "sh",
                    "-ec",
                    'export PGPASSWORD=$(cat /run/pg-password); exec pg_dump --snapshot="$1" '
                    "--no-password -Fc --create -h 127.0.0.1 -p 25432 "
                    "-U lite_bootstrap perlimen_lite",
                    "sh",
                    snapshot,
                ],
                stdout=dump,
                check=True,
            )
    (stage / "release").write_text(Path("/opt/perlimen-public/current").resolve().name + "\n")


def main() -> None:
    os.umask(0o077)
    if not DISK.is_mount() or DISK.stat().st_dev in (MEDIA.stat().st_dev, DB.stat().st_dev):
        raise RuntimeError("Separate backup disk required")
    if REPO.resolve() != REPO or REPO.stat().st_uid or stat.S_IMODE(REPO.stat().st_mode) != 0o700:
        raise RuntimeError("Expected the dedicated root-only Borg repository")
    with tempfile.TemporaryDirectory(dir="/var/lib", prefix="perlimen-capture-") as tmp:
        capture(Path(tmp))
        sp.run(
            [
                "borg",
                "create",
                "--stats",
                "--compression",
                "lz4",
                f"{REPO}::public-{{utcnow:%Y%m%dT%H%M%SZ}}",
                "database.dump",
                "media",
                "release",
            ],
            cwd=tmp,
            check=True,
        )
    sp.run(
        ["borg", "prune", "--glob-archives", "public-*", "--keep-within", "14d", REPO], check=True
    )
    sp.run(["borg", "compact", REPO], check=True)


if __name__ == "__main__":
    main()
