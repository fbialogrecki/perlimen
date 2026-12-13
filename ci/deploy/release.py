"""Build or promote one Perlimen monolith revision on the NUC."""

import argparse
import hashlib
import json
import os
import pwd
import re
import shutil
import signal
import stat
import subprocess as sp
import sys
import tarfile
import tempfile
import time
from contextlib import suppress
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path
from typing import IO, Any
from urllib.request import ProxyHandler, Request, build_opener

REPOSITORY = "fbialogrecki/perlimen"
HOST = Path("/opt/perlimen-public")
INSTALLED = Path("/usr/local/libexec/perlimen-release.py")
PYTHON = Path("python/bin/python3.13")
STDLIB = Path("lib/python3.13")
PACKAGES = Path("python") / STDLIB / "site-packages"
WEB = "perlimen-public-web.service"
API = "perlimen-public-api.service"
MIGRATE = "perlimen-public-migrate.service"
BASE_ENV = {"LANG": "C.UTF-8", "PATH": "/usr/bin:/bin", "HOME": "/tmp"}


def require(ok: object, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def commit(value: str) -> str:
    require(re.fullmatch(r"[a-f0-9]{40}", value), "Expected a full lowercase Git SHA")
    return value


def fetch(path: str) -> dict[str, Any]:
    req = Request(
        f"https://api.github.com/repos/{REPOSITORY}/{path}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "perlimen-release"},
    )
    with build_opener(ProxyHandler({})).open(req, timeout=15) as response:
        payload: dict[str, Any] = json.load(response)
    return payload


def run_path(sha: str) -> str:
    return f"actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}&per_page=100"


def latest(sha: str) -> tuple[int, int]:
    data = fetch(run_path(sha))
    runs = data["workflow_runs"]
    require(runs and len(runs) == data["total_count"], "Missing or incomplete main CI response")
    run = max(runs, key=lambda item: item["run_number"])
    require(
        run["head_sha"] == sha
        and run["path"].removesuffix("@main") == ".github/workflows/ci.yml"
        and run["event"] == "push"
        and run["head_branch"] == "main"
        and run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPOSITORY
        and run["status"] == "completed"
        and run["conclusion"] == "success",
        "Latest CI run is not a successful main push for this SHA",
    )
    run_id, attempt = run["id"], run["run_attempt"]
    require(
        type(run_id) is int and type(attempt) is int and min(run_id, attempt) > 0,
        "Invalid CI run or attempt",
    )
    return run_id, attempt


def verify(sha: str) -> tuple[int, int]:
    run, attempt = latest(commit(sha))
    data = fetch(f"actions/runs/{run}/attempts/{attempt}/jobs?per_page=100")
    jobs = data["jobs"]
    require(len(jobs) == data["total_count"], "Incomplete CI job list")
    for name in ("python", "web", "security", "ci-ok"):
        checks = [job for job in jobs if job["name"] == name]
        require(len(checks) == 1, f"Expected one {name} check in latest attempt")
        job = checks[0]
        require(
            job["head_sha"] == sha
            and job["head_branch"] == "main"
            and job["run_id"] == run
            and job["run_attempt"] == attempt
            and job["status"] == "completed"
            and job["conclusion"] == "success",
            f"{name} did not pass on this SHA in the current attempt",
        )
    require(latest(sha) == (run, attempt), "CI changed during verification")
    ref = fetch("git/ref/heads/main")
    require(
        ref["ref"] == "refs/heads/main"
        and ref["object"]["type"] == "commit"
        and ref["object"]["sha"] == sha,
        "main has moved",
    )
    return run, attempt


def gh(path: str) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(
        sp.check_output(
            ["/usr/bin/gh", "api", "--hostname", "github.com", f"repos/{REPOSITORY}/{path}"],
            timeout=30,
        )
    )
    return payload


def ship(sha: str, adopt: list[str] | None) -> None:
    """Wait in the invoking session. The installed controller independently checks GitHub."""
    require(os.geteuid() != 0, "Watch CI as the operator")
    require(
        Path(__file__).read_bytes() == INSTALLED.read_bytes(),
        "Review and reinstall the changed release controller first",
    )
    deadline = time.monotonic() + 1800
    print(f"Waiting for main CI {sha}", flush=True)
    while True:
        require(gh("git/ref/heads/main")["object"]["sha"] == sha, "main has moved")
        runs = gh(run_path(sha))["workflow_runs"]
        if runs:
            run = max(runs, key=lambda item: item["run_number"])
            if run["status"] == "completed":
                require(run["conclusion"] == "success", f"CI failed or cancelled: run {run['id']}")
                break
        require(time.monotonic() < deadline, "Timed out waiting for CI")
        time.sleep(15)
    command = ["/usr/bin/sudo", "-n", "/usr/bin/python3", "-I", str(INSTALLED), "deploy", sha]
    if adopt:
        command += ["--adopt-current", *(commit(value) for value in adopt)]
    sp.run(command, env=BASE_ENV, check=True)


def assemble() -> None:
    """Runs inside the unprivileged build namespace. Never package the checkout or a venv."""
    out = Path("/release")
    py = Path("/tools/python")
    sp.run(
        [
            "uv",
            "sync",
            "--frozen",
            "--no-dev",
            "--no-editable",
            "--no-python-downloads",
            "--python",
            str(py / "bin/python3.13"),
            "--link-mode",
            "copy",
        ],
        check=True,
    )
    sp.run(["bun", "install", "--frozen-lockfile", "--ignore-scripts"], cwd="apps/web", check=True)
    sp.run(["bun", "run", "build"], cwd="apps/web", check=True)
    (out / PYTHON).parent.mkdir(parents=True)
    shutil.copy(py / "bin/python3.13", out / PYTHON)
    shutil.copytree(
        py / STDLIB,
        out / "python" / STDLIB,
        ignore=shutil.ignore_patterns(
            "__pycache__", "site-packages", "idlelib", "tkinter", "_tkinter.*", "ensurepip"
        ),
    )
    shutil.copytree(
        Path(".venv") / STDLIB / "site-packages",
        out / PACKAGES,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copytree(
        "perlimen_lite",
        out / "perlimen_lite",
        ignore=shutil.ignore_patterns("tests", "__pycache__"),
    )
    shutil.copy("ops/systemd/with-credentials.sh", out)
    shutil.copy("/tools/bun", out)
    shutil.copytree("apps/web/.next/standalone", out / "web")
    sp.run(
        [
            str(out / PYTHON),
            "-B",
            "-c",
            "from perlimen_lite import migrate,serve; import social,users,events,media",
        ],
        cwd=out,
        check=True,
    )
    sp.run([str(out / "bun"), "-e", "require('next')"], cwd=out / "web", check=True)


def build(sha: str, dest: Path, previous: str | None = None) -> None:
    require(os.geteuid() != 0, "Never build as root")
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    py = (home / ".local/share/uv/python/cpython-3.13-linux-x86_64-gnu").resolve(strict=True)
    bun = (home / ".bun/bin/bun").resolve(strict=True)
    with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
        stage = Path(tmp)
        git = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper="]
        env = BASE_ENV | {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_NO_REPLACE_OBJECTS": "1",
        }
        if previous:
            sp.run(
                [
                    *git,
                    "clone",
                    "--no-tags",
                    "--no-checkout",
                    "--single-branch",
                    "-b",
                    "main",
                    f"https://github.com/{REPOSITORY}.git",
                    "repo",
                ],
                cwd=stage,
                env=env,
                timeout=120,
                check=True,
            )
            git += ["-C", str(stage / "repo")]
            tip = sp.check_output([*git, "rev-parse", "HEAD"], env=env, text=True)
            require(tip.strip() == sha, "main moved before checkout")
            sp.run(
                [*git, "merge-base", "--is-ancestor", commit(previous), sha], env=env, check=True
            )
        archive = stage / "source.tar"
        inputs = [
            "apps/web",
            "perlimen_lite",
            "libs/py",
            "services",
            "pyproject.toml",
            ".python-version",
            "uv.lock",
            "ops/systemd/with-credentials.sh",
        ]
        sp.run(
            [*git, "archive", "-o", str(archive), commit(sha), "--", *inputs], env=env, check=True
        )
        with tarfile.open(archive) as source:
            source.extractall(stage / "src", filter="data")
        dest.mkdir()
        # Mount only the clean source, build tools and public trust/network configuration.
        # fmt: off
        command = [
            "bwrap", "--unshare-all", "--share-net", "--die-with-parent", "--new-session",
            "--ro-bind", "/usr", "/usr", "--tmpfs", "/usr/local",
            "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", "/etc/resolv.conf", "/etc/resolv.conf",
            "--ro-bind", "/etc/hosts", "/etc/hosts",
            "--ro-bind", "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem", "/etc/ca.pem",
            "--ro-bind", str(bun), "/tools/bun", "--ro-bind", str(py), "/tools/python",
            "--ro-bind", str(Path(__file__).resolve()), "/controller.py",
            "--bind", str(stage / "src"), "/src", "--bind", str(dest), "/release",
            "--chdir", "/src", "--", "/usr/bin/python3", "-I", "/controller.py", "_assemble",
        ]
        # fmt: on
        sp.run(
            command,
            env=BASE_ENV
            | {
                "PATH": "/tools:/usr/bin:/bin",
                "SSL_CERT_FILE": "/etc/ca.pem",
                "AUTH_COOKIE_SECURE": "true",
                "NEXT_TELEMETRY_DISABLED": "1",
            },
            stdout=sys.stderr,
            timeout=1200,
            check=True,
        )


def stream(sha: str, previous: str) -> None:
    with tempfile.TemporaryDirectory(dir="/var/tmp") as tmp:
        tree = Path(tmp) / "bundle"
        build(sha, tree, previous)
        sp.run(["tar", "-cf", "-", "-C", str(tree), "."], check=True)


def unpack(source: IO[bytes], stage: Path) -> None:
    """Read from a pipe into a fresh root-only directory. Never follow worker paths."""
    size = 0
    with tarfile.open(fileobj=source, mode="r|") as archive:
        for i, member in enumerate(archive):
            size += member.size
            path = Path(member.name)
            require(i < 50000 and member.size >= 0 and size <= 1024**3, "Unexpected release size")
            require(not path.is_absolute() and ".." not in path.parts, "Invalid release path")
            if member.isdir():
                continue
            require(
                member.isfile()
                and path.parts
                and path.parts[0]
                in {"web", "python", "perlimen_lite", "bun", "with-credentials.sh"},
                "Unexpected release member or link",
            )
            file = archive.extractfile(member)
            if file is None:
                raise RuntimeError("Missing release content")
            target = stage / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as dest:
                shutil.copyfileobj(file, dest)
            target.chmod(0o755 if path in {PYTHON, Path("bun")} else 0o644)
    for artifact in (
        PYTHON,
        "bun",
        "web/server.js",
        "web/.next/BUILD_ID",
        "with-credentials.sh",
        "perlimen_lite/serve.py",
    ):
        require((stage / artifact).stat().st_size, f"Empty artifact: {artifact}")
    require((stage / "web/.next/static").is_dir(), "Missing static assets")


def migrations(tree: Path) -> dict[Path, bytes]:
    paths = [tree / "perlimen_lite" / name for name in ("database.py", "migrate.py")]
    for domain in ("events", "users", "social", "media"):
        root = tree / PACKAGES / domain / "migrations"
        require(
            (root / "env.py").is_file() and any((root / "versions").glob("*.py")),
            f"Missing {domain} migrations",
        )
        paths.extend(root.rglob("*.py"))
    return {p.relative_to(tree): hashlib.sha256(p.read_bytes()).digest() for p in paths}


def systemctl(*args: str) -> str:
    return sp.check_output(["systemctl", *args], env=BASE_ENV, text=True, timeout=360).strip()


def prop(unit: str, name: str) -> str:
    return systemctl("show", "-p", name, "--value", unit)


def check_units() -> None:
    backup = prop("perlimen-public-backup.service", "ExecStart")
    require(
        "path=/usr/bin/python3 " in backup and str(HOST) not in backup,
        "Use a separate trusted backup interpreter",
    )
    for unit in (API, WEB, MIGRATE):
        require(
            prop(unit, "User")
            == ("perlimen-public" if unit == API else unit.removesuffix(".service"))
            and prop(unit, "NoNewPrivileges") == "yes"
            and prop(unit, "ProtectSystem") == "strict",
            f"Check service identity and isolation for {unit}",
        )


def http(url: str, expected: int = 200) -> None:
    code = sp.check_output(
        [
            "curl",
            "-q",
            "--noproxy",
            "*",
            "--silent",
            "--show-error",
            "--max-time",
            "12",
            "--header",
            "Host: perlimen.com",
            "--output",
            os.devnull,
            "--write-out",
            "%{http_code}",
            url,
        ],
        env=BASE_ENV,
        text=True,
        timeout=15,
    )
    require(code == str(expected), f"Unexpected HTTP {code} at {url}")


def healthy(release: Path) -> None:
    for unit, directory in ((API, release), (WEB, release / "web")):
        pid = int(prop(unit, "MainPID"))
        require(
            pid > 0 and Path(f"/proc/{pid}/cwd").resolve(strict=True) == directory,
            f"Wrong active revision for {unit}",
        )
    http("http://127.0.0.1:23800/healthz")
    http("http://127.0.0.1:23800/readyz")
    http("http://127.0.0.1:23300/login")
    http("http://127.0.0.1:23300/api/me", 401)


def public_health() -> None:
    http("https://perlimen.com/login")
    http("https://perlimen.com/api/me", 401)


def point(name: str, target: Path) -> None:
    with tempfile.TemporaryDirectory(dir=HOST) as tmp:
        link = Path(tmp) / name
        link.symlink_to(target)
        link.replace(HOST / name)


def activate(release: Path) -> None:
    before = prop(MIGRATE, "InvocationID")
    systemctl("stop", WEB, API)
    point("current", release)
    systemctl("start", WEB)
    after = prop(MIGRATE, "InvocationID")
    require(
        after
        and after != before
        and prop(MIGRATE, "Result") == "success"
        and prop(MIGRATE, "ExecMainStatus") == "0",
        "Fresh successful migration required",
    )
    healthy(release)


def interrupted(signum: int, frame: object) -> None:
    raise InterruptedError(f"Release interrupted by signal {signum}")


def switch(old: Path, new: Path) -> None:
    require(
        migrations(old) == migrations(new),
        "Migration inputs changed. Hold for a reviewed migration and recovery plan.",
    )

    previous = linked("previous") if (HOST / "previous").is_symlink() else None
    point("previous", old)
    handlers = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGHUP, signal.SIGTERM)}
    public_error: Exception | None = None
    try:
        activate(new)
        try:
            public_health()
        except (RuntimeError, OSError, sp.SubprocessError) as error:
            healthy(new)
            public_error = error
    except BaseException:
        print(f"Activation failed. Restoring {old.name}", file=sys.stderr, flush=True)
        if linked("current") == old:
            systemctl("start", WEB)
            healthy(old)
        else:
            activate(old)
        if previous:
            point("previous", previous)
        public_health()
        raise
    finally:
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
    if public_error:
        raise RuntimeError(
            f"Kept locally healthy {new.name}. Public verification failed ({public_error}). "
            "Inspect the public route before rollback."
        )


def trusted(path: Path) -> None:
    info = path.lstat()
    require(
        stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
        f"Expected a root-controlled directory at {path}",
    )


def protected_release(tree: Path) -> None:
    trusted(tree)
    legacy = not (tree / ".ci-main").exists()
    for path in tree.rglob("*"):
        info = path.lstat()
        mode = info.st_mode
        if stat.S_ISLNK(mode):
            # The original standalone CPython has internal interpreter and terminfo links.
            safe = legacy and path.resolve(strict=True).is_relative_to(tree)
        else:
            safe = (stat.S_ISDIR(mode) or stat.S_ISREG(mode)) and not mode & 0o022
        require(info.st_uid == 0 and safe, f"Unsafe release entry at {path}")


def linked(name: str) -> Path:
    link = HOST / name
    release = link.readlink()
    require(release == HOST / "releases" / commit(release.name), f"Unexpected {name} link")
    protected_release(release)
    return release


def candidate(sha: str, ancestor: str, stage: Path) -> None:
    def expired(signum: int, frame: object) -> None:
        raise TimeoutError("Build worker exceeded 25 minutes")

    uid = int(os.environ["SUDO_UID"])
    require(uid > 0, "Invoke as an unprivileged user through sudo")
    account = pwd.getpwuid(uid)
    with sp.Popen(
        ["/usr/bin/python3", "-I", str(INSTALLED), "_stream", sha, ancestor],
        user=uid,
        group=account.pw_gid,
        extra_groups=[],
        env=BASE_ENV,
        cwd="/",
        start_new_session=True,
        umask=0o022,
        stdin=sp.DEVNULL,
        stdout=sp.PIPE,
    ) as worker:
        assert worker.stdout is not None
        handlers = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGHUP, signal.SIGTERM)}
        previous = signal.signal(signal.SIGALRM, expired)
        signal.alarm(1500)
        try:
            unpack(worker.stdout, stage)
            worker.stdout.read(10240)
            require(worker.wait(timeout=90) == 0, "Build worker failed")
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(worker.pid, signal.SIGKILL)
            raise
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous)
            for sig, handler in handlers.items():
                signal.signal(sig, handler)


def deploy(sha: str, adopt: list[str] | None = None) -> None:
    old = linked("current")
    healthy(old)
    public_health()
    if sha == old.name:
        print(f"Already healthy at {sha}")
        return
    new = HOST / "releases" / sha
    require(not new.exists() and not new.is_symlink(), "Release already exists. Inspect first.")
    ancestor = old.name
    if adopt:
        live, base = adopt
        require(
            commit(live) == old.name and not (old / ".ci-main").exists(),
            "Initial adoption requires the exact untracked live SHA",
        )
        ancestor = commit(base)
    proof = verify(sha)
    with tempfile.TemporaryDirectory(dir=new.parent) as tmp:
        stage = Path(tmp)
        candidate(sha, ancestor, stage)
        require(migrations(old) == migrations(stage), "Changed migration inputs require review")
        healthy(old)
        public_health()
        require(verify(sha) == proof and linked("current") == old, "CI or baseline changed")
        (stage / ".ci-main").write_text(f"{sha} {proof[0]} {proof[1]}\n")
        stage.chmod(0o755)
        stage.rename(new)
    switch(old, new)
    print(f"Deployed {sha} from CI run {proof[0]} attempt {proof[1]}")


def production(sha: str, rollback: bool, adopt: list[str] | None) -> None:
    require(
        Path(__file__) == INSTALLED and sys.flags.isolated and os.geteuid() == 0,
        "Use sudo /usr/bin/python3 -I with the installed controller",
    )
    os.umask(0o022)
    trusted(INSTALLED.parent.parent)
    trusted(INSTALLED.parent)
    info = INSTALLED.lstat()
    require(
        stat.S_ISREG(info.st_mode) and not info.st_uid and not info.st_mode & 0o022,
        "Expected root-owned controller",
    )
    trusted(HOST.parent)
    trusted(HOST)
    trusted(HOST / "releases")
    fd = os.open(HOST, os.O_DIRECTORY)
    try:
        flock(fd, LOCK_EX | LOCK_NB)
        check_units()
        if rollback:
            old, previous = linked("current"), linked("previous")
            require(previous.name == sha and old != previous, "Expected previous release SHA")
            switch(old, previous)
            print(f"Rolled back to {sha}")
        else:
            deploy(sha, adopt)
    finally:
        os.close(fd)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("verify", "build", "ship", "deploy", "rollback"):
        sub = commands.add_parser(name)
        sub.add_argument("sha")
        if name == "build":
            sub.add_argument("dest", type=Path)
        elif name in ("ship", "deploy"):
            sub.add_argument("--adopt-current", nargs=2, metavar=("INSTALLED", "ANCESTOR"))
    if os.geteuid() != 0:
        if sys.argv[1:] == ["_assemble"]:
            assemble()
            return
        if sys.argv[1:2] == ["_stream"]:
            stream(commit(sys.argv[2]), commit(sys.argv[3]))
            return
    args = parser.parse_args()
    sha = commit(args.sha)
    if args.action == "verify":
        print(f"Verified main {sha}, CI run/attempt {verify(sha)}")
    elif args.action == "ship":
        ship(sha, args.adopt_current)
    elif args.action == "build":
        build(sha, args.dest.absolute())
    else:
        production(sha, args.action == "rollback", getattr(args, "adopt_current", None))


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
        sp.SubprocessError,
        tarfile.TarError,
    ) as error:
        sys.exit(f"Release failed: {error}")
