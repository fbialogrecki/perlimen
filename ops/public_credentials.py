"""Sync the dedicated public BWS project to host+TPM credentials at deploy time."""

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

ROOT = Path("/etc/credstore.encrypted/perlimen-public")
SMTP = "THRESHOLD_SMTP_PASSWORD"
KEYS = {
    "TUNNEL_TOKEN",
    "THRESHOLD_INTERNAL_TOKEN",
    "THRESHOLD_AUTH_PASSWORD_PEPPER_CURRENT",
    "THRESHOLD_AUTH_SESSION_TOKEN_HMAC_KEY",
    "THRESHOLD_AUTH_AUDIT_HASH_KEY",
    "PERLIMEN_LITE_BOOTSTRAP_PASSWORD",
    *(
        f"PERLIMEN_LITE_{domain}_{role}_PASSWORD"
        for domain in ("USERS", "SOCIAL", "EVENTS", "MEDIA")
        for role in ("RUNTIME", "MIGRATION")
    ),
}


def project_id(projects: list[dict[str, str]]) -> str:
    if len(projects) != 1 or projects[0]["name"] != "perlimen-public":
        raise ValueError("Expected access only to the perlimen-public project.")
    return str(UUID(projects[0]["id"]))


def select(rows: list[dict[str, str]], project: str) -> dict[str, str]:
    values = {}
    for row in rows:
        key = row["key"]
        if row["projectId"] != project or key not in KEYS | {SMTP} or key in values:
            raise ValueError("Unexpected project, credential name or duplicate.")
        values[key] = row["value"]
    missing = KEYS - values.keys()
    if missing:
        raise ValueError("Missing BWS entries: " + ", ".join(sorted(missing)))
    if any(
        not isinstance(v, str)
        or len(v) < 32
        or not v.isascii()
        or not v.isprintable()
        or v.strip() != v
        for v in values.values()
    ) or len(set(values.values())) != len(values):
        raise ValueError("Use distinct, single-line ASCII credentials of at least 32 characters.")
    if SMTP in values and not values[SMTP].startswith("re_"):
        raise ValueError("Expected a Resend sending key.")
    return values


def install(values: dict[str, str], root: Path) -> None:
    if (root / "current" / SMTP).exists() and SMTP not in values:
        raise ValueError("Refusing to remove an installed SMTP credential.")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    generation = Path(tempfile.mkdtemp(prefix="generation-", dir=root))
    link = root / (".next-" + uuid4().hex)
    try:
        for name in sorted(values):
            target = generation / name
            subprocess.run(
                [
                    "/usr/bin/systemd-creds",
                    "encrypt",
                    "--with-key=host+tpm2",
                    "--name=" + name,
                    "-",
                    str(target),
                ],
                input=values[name].encode(),
                check=True,
            )
            restored = subprocess.check_output(
                ["/usr/bin/systemd-creds", "decrypt", "--name=" + name, str(target), "-"]
            )
            if restored != values[name].encode():
                raise ValueError("Credential round-trip verification failed.")
        link.symlink_to(generation.name)
        link.replace(root / "current")
    finally:
        link.unlink(missing_ok=True)
        if (root / "current").resolve() != generation:
            shutil.rmtree(generation)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--names", action="store_true", help="list required BWS entry names")
    group.add_argument("--install", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.names:
        print("\n".join(sorted(KEYS)))
        return
    if args.install:
        if os.geteuid() != 0:
            sys.exit("Installer requires root.")
        os.umask(0o077)
        project, rows = json.load(sys.stdin)
        install(select(rows, project), ROOT)
        return
    if os.geteuid() == 0 or not sys.stdin.isatty():
        sys.exit("Run as the operator in an interactive terminal, without sudo.")
    subprocess.run(["sudo", "-v"], check=True)
    token = getpass.getpass("Read-only perlimen-public BWS token: ")
    if not token:
        sys.exit("No token provided.")
    with tempfile.TemporaryDirectory(dir=f"/run/user/{os.getuid()}") as session:
        env = {"HOME": session, "PATH": os.defpath, "BWS_ACCESS_TOKEN": token}
        if os.environ.get("BWS_SERVER_URL"):
            env["BWS_SERVER_URL"] = os.environ["BWS_SERVER_URL"]

        def bws(*cmd: str) -> list[dict[str, str]]:
            records: list[dict[str, str]] = json.loads(
                subprocess.check_output(
                    [str(Path.home() / ".cargo/bin/bws"), *cmd],
                    env=env,
                    stderr=subprocess.DEVNULL,
                    timeout=60,
                )
            )

            return records

        project = project_id(bws("project", "list"))
        rows = bws("secret", "list", project)
        select(rows, project)
        subprocess.run(
            ["sudo", "-n", "/usr/bin/python3", "-I", str(Path(__file__).resolve()), "--install"],
            input=json.dumps([project, rows]).encode(),
            check=True,
        )
    print("Encrypted credentials installed and verified. No services were restarted.")


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, json.JSONDecodeError):
        sys.exit("Credential sync failed. Check BWS access, CLI configuration, sudo and TPM.")
    except ValueError as exc:
        sys.exit(str(exc))
