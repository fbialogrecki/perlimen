"""Back up the public monolith and verify a Borg archive in a disposable PostgreSQL."""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess as sp
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO

import psycopg

DISK = Path("/mnt/backup")
REPO = DISK / "borg/perlimen-public"
MEDIA = Path("/var/lib/perlimen-public/media")
DB = Path("/var/lib/containers/storage/volumes/perlimen-public-pg/_data")
CURRENT = Path("/opt/perlimen-public/current")

ARCHIVE_FORMAT = "public-%Y%m%dT%H%M%SZ"
DOMAINS = ("users", "social", "events", "media")
MEDIA_SQL = """
    SELECT coalesce(json_object_agg(name, size_bytes), '{}') FROM (
        SELECT id || '.original' AS name, size_bytes FROM media.media_assets
        WHERE status = 'ready' AND deleted_at IS NULL
        UNION ALL
        SELECT d.asset_id || '.' || d.variant || '.webp', d.size_bytes
        FROM media.media_derivatives d JOIN media.media_assets a ON a.id = d.asset_id
        WHERE a.status = 'ready' AND a.deleted_at IS NULL
    ) blobs
"""
# Fixed domain names only. A second head in any schema fails the scalar subquery.
LEDGER_SQL = (
    "SELECT json_build_object("
    + ", ".join(
        f"""'{d}', (
        SELECT json_build_array((SELECT version_num FROM {d}.alembic_version),
               count(*), bool_and(pg_get_userbyid(n.nspowner) = 'lite_{d}_migration'
                   AND pg_get_userbyid(c.relowner) = 'lite_{d}_migration'
                   AND has_schema_privilege('lite_{d}_runtime', n.oid, 'USAGE')
                   AND has_table_privilege('lite_{d}_runtime', c.oid, 'SELECT')
                   AND NOT has_table_privilege('lite_{d}_runtime',
                       '{d}.alembic_version', 'INSERT, UPDATE, DELETE')))
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = '{d}' AND c.relkind = 'r'
    )"""
        for d in DOMAINS
    )
    + ")"
)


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
    release = CURRENT.resolve(strict=True)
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
        expected = next(conn.execute(MEDIA_SQL))[0]
        ledger = next(conn.execute(LEDGER_SQL))[0]
        (stage / "ledger.json").write_text(json.dumps(ledger))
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
    if CURRENT.resolve(strict=True) != release:
        raise RuntimeError("Release changed during capture")
    (stage / "release").write_text(release.name + "\n")


def archive_age(name: str, now: datetime) -> timedelta:
    if not re.fullmatch(r"public-[0-9]{8}T[0-9]{6}Z", name):
        raise ValueError("Missing or invalid public Borg archive")
    age = now - datetime.strptime(name, ARCHIVE_FORMAT).replace(tzinfo=UTC)
    if not timedelta() <= age <= timedelta(hours=30):
        raise ValueError("Backup is over 30 hours old or dated in the future")
    return age


@contextmanager
def scratch_postgres() -> Iterator[str]:
    # The only writable storage for restored data is a private tmpfs. Even an
    # interrupted drill expires. Connections use the container's Unix socket only.
    container = sp.check_output(
        [
            "podman",
            "run",
            "--rm",
            "--detach",
            "--timeout=900",
            "--network=none",
            "--pull=never",
            "--http-proxy=false",
            "--log-driver=none",
            "--read-only",
            "--read-only-tmpfs=false",
            "--user=postgres",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--image-volume=ignore",
            "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=512m,mode=1777",
            "--entrypoint=/bin/sh",
            "docker.io/library/postgres:17-alpine",
            "-ec",
            "initdb -U lite_bootstrap --auth-local=trust --auth-host=reject -D /tmp/pgdata; "
            "exec postgres -D /tmp/pgdata -k /tmp -c listen_addresses= "
            "-c log_min_error_statement=panic",
        ],
        text=True,
    ).strip()
    if not re.fullmatch("[a-f0-9]{64}", container):
        raise RuntimeError("Missing scratch container ID")
    try:
        info = json.loads(sp.check_output(["podman", "inspect", container]))[0]
        if (
            info["HostConfig"]["NetworkMode"] != "none"
            or info["Mounts"]
            or not info["HostConfig"]["ReadonlyRootfs"]
            or any(p is not None for p in info["NetworkSettings"]["Ports"].values())
            or sp.check_output(["podman", "port", container]).strip()
        ):
            raise RuntimeError("Scratch PostgreSQL is not isolated")
        sp.run(
            [
                "podman",
                "exec",
                container,
                "sh",
                "-ec",
                "for n in $(seq 1 60); do "
                "pg_isready -q -h /tmp -U lite_bootstrap -d postgres && exit 0; "
                "sleep 0.25; done; exit 1",
            ],
            check=True,
        )
        yield container
    finally:
        sp.run(["podman", "rm", "--force", "--ignore", container], check=True, stdout=sp.DEVNULL)
        if sp.run(["podman", "container", "exists", container]).returncode != 1:
            raise RuntimeError("Scratch PostgreSQL removal not confirmed")


def restore(dump: BinaryIO, container: str) -> tuple[dict[str, list[Any]], dict[str, int]]:
    target = ["podman", "exec", "-i", container]
    connection = ["-h", "/tmp", "-U", "lite_bootstrap", "--no-password"]
    psql = [*target, "psql", *connection, "-XAtq", "-v", "ON_ERROR_STOP=1"]
    roles = "".join(
        f"CREATE ROLE lite_{d}_{p} LOGIN NOINHERIT;"
        for d in DOMAINS
        for p in ("migration", "runtime")
    )
    sp.run([*psql, "-d", "postgres"], input=roles.encode(), check=True)
    # pg_restore diagnostics can quote actual rows. Never put them into the journal.
    dump.seek(0)
    sp.run(
        [*target, "pg_restore", *connection, "--exit-on-error", "--create", "-d", "postgres"],
        stdin=dump,
        check=True,
        stderr=sp.DEVNULL,
    )
    query = [*psql, "-d", "perlimen_lite"]
    ledger = json.loads(sp.check_output(query, input=LEDGER_SQL.encode(), stderr=sp.DEVNULL))
    for domain in DOMAINS:
        head, tables, privileges = ledger[domain]
        if not head or tables < 2 or not privileges:
            raise RuntimeError(f"Invalid restored {domain} schema, ownership or grants")
    expected = json.loads(sp.check_output(query, input=MEDIA_SQL.encode(), stderr=sp.DEVNULL))
    return ledger, expected


def unpack(
    archive: tarfile.TarFile, dump: BinaryIO
) -> tuple[dict[str, list[Any]] | None, dict[str, int]]:
    # Never materialize archive paths as root. Anonymous files vanish on close,
    # even after a crash. Retain the dump and at most one media blob at a time.
    media: dict[str, int] = {}
    seen: set[str] = set()
    ledger = None
    for item in archive:
        if item.name in seen:
            raise ValueError("Duplicate archive entry")
        seen.add(item.name)
        if item.name == "media" and item.isdir() and item.mode == 0o700:
            continue
        if not item.isreg() or item.mode != 0o600 or item.size > 512 << 20:
            raise ValueError("Unsafe or oversized archive entry")
        source = archive.extractfile(item)
        if source is None:
            raise ValueError("Missing archive payload")
        with source:
            if item.name == "database.dump":
                shutil.copyfileobj(source, dump)
            elif item.name == "release" and re.fullmatch(b"[0-9a-f]{40}\n", source.read(42)):
                continue
            elif item.name == "ledger.json" and item.size < 4096:
                ledger = json.load(source)
            elif item.name.startswith("media/") and item.name.count("/") == 1:
                with tempfile.TemporaryFile(dir="/run") as blob:
                    shutil.copyfileobj(source, blob)
                    media[Path(item.name).name] = blob.tell()
            else:
                raise ValueError("Unexpected archive entry or release marker")
    if not {"database.dump", "media", "release"} <= seen:
        raise ValueError("Incomplete backup")
    return ledger, media


def verify_archive(name: str, *, require_ledger: bool = False) -> None:
    sp.run(
        ["borg", "check", "--archives-only", "--verify-data", "--glob-archives", name, REPO],
        check=True,
    )
    with tempfile.TemporaryFile(dir="/run") as dump:
        cmd = ["borg", "export-tar", f"{REPO}::{name}", "-"]
        with sp.Popen(cmd, stdout=sp.PIPE, stderr=sp.DEVNULL) as export:
            assert export.stdout is not None
            # Python 3.13+ supports bounded-memory streaming ahead of typeshed.
            with tarfile.open(fileobj=export.stdout, mode="r|", stream=True) as stream:  # type: ignore[call-overload]
                snapshot, media = unpack(stream, dump)
            # Drain the tar trailer before waiting on a potentially full pipe.
            while export.stdout.read(65536):
                pass
            if export.wait():
                raise RuntimeError("Archive export failed")
        with scratch_postgres() as container:
            ledger, expected = restore(dump, container)
    if (require_ledger or snapshot is not None) and ledger != snapshot:
        raise RuntimeError("Restored ledger differs from backup snapshot")
    if media != expected:
        raise RuntimeError("Restored media differs from the database")
    print(f"{name} verified: {sum(v[1] for v in ledger.values())} tables, {len(expected)} blobs")


def backup() -> None:
    if DISK.stat().st_dev in (MEDIA.stat().st_dev, DB.stat().st_dev):
        raise RuntimeError("Separate backup disk required")
    with tempfile.TemporaryDirectory(dir="/var/lib", prefix="perlimen-capture-") as tmp:
        capture(Path(tmp))
        name = datetime.now(UTC).strftime(ARCHIVE_FORMAT)
        sp.run(
            [
                "borg",
                "create",
                "--stats",
                "--compression",
                "lz4",
                f"{REPO}::{name}",
                "database.dump",
                "media",
                "release",
                "ledger.json",
            ],
            cwd=tmp,
            check=True,
        )
    verify_archive(name, require_ledger=True)
    sp.run(
        ["borg", "prune", "--glob-archives", "public-*", "--keep-within", "14d", REPO], check=True
    )
    sp.run(["borg", "compact", REPO], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--age", action="store_true", help="require a backup within 30 hours")
    mode.add_argument(
        "--verify", action="store_true", help="restore the latest backup in isolation"
    )
    args = parser.parse_args()
    os.umask(0o077)
    if (
        not DISK.is_mount()
        or REPO.resolve() != REPO
        or REPO.stat().st_uid
        or stat.S_IMODE(REPO.stat().st_mode) != 0o700
    ):
        raise RuntimeError("Expected the dedicated root-only Borg repository")
    if args.age or args.verify:
        cmd = ["borg", "list", "--last=1", "--glob-archives=public-*", "--format={archive}{NL}"]
        name = sp.check_output([*cmd, REPO], text=True).strip()
        print(f"{name} age {archive_age(name, datetime.now(UTC))}")
        if args.verify:
            verify_archive(name)
    else:
        backup()


if __name__ == "__main__":
    main()
