"""Read-only Perlimen host and delivery checks. Run as the maintainer on the NUC."""

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURRENT = Path("/opt/perlimen-public/current")
BACKUP = "/usr/local/libexec/perlimen-public-backup.py"


def run(*args: str) -> str:
    return subprocess.check_output(
        args, cwd=ROOT, text=True, timeout=30, stderr=subprocess.DEVNULL
    ).strip()


def remote() -> str:
    return run("git", "ls-remote", "--exit-code", "origin", "refs/heads/main").split()[0]


def ci(sha: str) -> str:
    runs = json.loads(
        run(
            "gh",
            "run",
            "list",
            "--repo",
            "fbialogrecki/perlimen",
            "-w",
            "ci.yml",
            "--branch",
            "main",
            "--event",
            "push",
            "--commit",
            sha,
            "--limit",
            "1",
            "--json",
            "headSha,status,conclusion",
        )
    )
    if not runs or runs[0]["headSha"] != sha:
        return "missing"
    return str(runs[0]["conclusion"] or runs[0]["status"])


def http(url: str) -> str:
    return run(
        "curl",
        "-q",
        "--noproxy",
        "*",
        "--silent",
        "--max-time",
        "12",
        "-o",
        "/dev/null",
        "-w",
        "%{http_code}",
        url,
    )


def process_revision(component: str) -> str:
    pid = int(run("systemctl", "show", f"perlimen-public-{component}", "-p", "MainPID", "--value"))
    cwd = Path(run("sudo", "-n", "readlink", "-e", f"/proc/{pid}/cwd"))
    if component == "web":
        if cwd.name != "web":
            return "unexpected web directory"
        cwd = cwd.parent
    if cwd.parent != CURRENT.parent / "releases":
        return "unexpected release directory"
    return cwd.name


def main() -> int:
    failed = []
    sha = run("git", "rev-parse", "refs/heads/main")
    print(f"Local main  {sha}")

    def check(label: str, query: Callable[[], str], expected: str | None = None) -> None:
        try:
            value = query()
            ok = bool(value) if expected is None else value == expected
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as error:
            value, ok = f"unavailable ({type(error).__name__})", False
        if not ok:
            failed.append(label)
        print(f"{'ok' if ok else 'CHECK':5} {label:24} {value}")

    def checkout() -> str:
        if run("git", "status", "--porcelain"):
            return "dirty"
        return run("git", "rev-parse", "--abbrev-ref", "HEAD")

    check("Checkout", checkout, "main")
    check("Remote main", remote, sha)
    check("CI (main push)", lambda: ci(sha), "success")
    check("Release", lambda: CURRENT.resolve(strict=True).name, sha)
    print(
        "Worktrees",
        len(re.findall(r"^worktree ", run("git", "worktree", "list", "--porcelain"), re.M)),
    )
    for component in ("web", "api", "db", "cloudflared", "backup.timer"):
        check(
            component,
            partial(run, "systemctl", "is-active", f"perlimen-public-{component}"),
            "active",
        )
    for component in ("api", "web"):
        check(f"{component} process", partial(process_revision, component), sha)
    check(
        "Last migration",
        partial(
            run, "systemctl", "show", "perlimen-public-migrate.service", "-p", "Result", "--value"
        ),
        "success",
    )
    for route in ("healthz", "readyz"):
        check(route, partial(http, f"http://127.0.0.1:23800/{route}"), "200")
    check("Connector", lambda: http("http://127.0.0.1:23041/ready"), "200")
    check("Public web", lambda: http("https://perlimen.com/"), "200")
    check("Anonymous session", lambda: http("https://perlimen.com/api/me"), "401")
    check(
        "Last backup result",
        lambda: run(
            "systemctl", "show", "perlimen-public-backup.service", "-p", "Result", "--value"
        ),
        "success",
    )
    check(
        "Backup freshness",
        lambda: run("sudo", "-n", "/usr/bin/python3", "-I", "-B", BACKUP, "--age"),
    )
    for unit in ("hermes-gateway", "perlimen-ready.timer"):
        check(unit, partial(run, "systemctl", "--user", "is-active", unit), "active")
    for path in ("/opt", "/mnt/backup"):
        print(f"{path} free: {shutil.disk_usage(path).free / 2**30:.1f} GiB")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
