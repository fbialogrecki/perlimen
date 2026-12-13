"""Deployment policy tests run without GitHub, sudo, systemd or production data."""

import importlib.util
import io
import tarfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

import pytest

controller = Path(__file__).resolve().parents[2] / "ci/deploy/release.py"
spec = importlib.util.spec_from_file_location("release", controller)
assert spec is not None and spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)

OLD, NEW, BASE = "a" * 40, "b" * 40, "c" * 40
RUN = {
    "id": 123,
    "run_number": 10,
    "run_attempt": 2,
    "path": ".github/workflows/ci.yml",
    "event": "push",
    "head_branch": "main",
    "head_sha": NEW,
    "status": "completed",
    "conclusion": "success",
    "repository": {"full_name": release.REPOSITORY},
    "head_repository": {"full_name": release.REPOSITORY},
}
RUNS = {"total_count": 1, "workflow_runs": [RUN]}
JOB = {
    "name": "ci-ok",
    "run_id": 123,
    "run_attempt": 2,
    "head_branch": "main",
    "head_sha": NEW,
    "status": "completed",
    "conclusion": "success",
}
JOBS = [JOB | {"name": name} for name in ("web", "python", "security", "ci-ok")]
CHECKS = {"jobs": JOBS, "total_count": len(JOBS)}
TIP = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": NEW}}


def test_gate_requires_exact_main_push_run_attempt_and_all_checks():
    with patch.object(release, "fetch", side_effect=[RUNS, CHECKS, RUNS, TIP]) as api:
        assert release.verify(NEW) == (123, 2)
    assert api.call_args_list[1] == call("actions/runs/123/attempts/2/jobs?per_page=100")
    assert api.call_args_list[-1] == call("git/ref/heads/main")
    with patch.object(release, "fetch") as api, pytest.raises(RuntimeError):
        release.verify("short")
    api.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        {"head_branch": "other"},
        {"head_sha": OLD},
        {"event": "pull_request"},
        {"path": ".github/workflows/fake.yml"},
        {"head_repository": {"full_name": "other/perlimen"}},
        {"status": "in_progress"},
        {"conclusion": "failure"},
    ],
)
def test_old_success_never_overrides_newer_failure(change):
    runs = {"total_count": 2, "workflow_runs": [RUN, RUN | {"run_number": 11} | change]}
    with patch.object(release, "fetch", return_value=runs), pytest.raises(RuntimeError):
        release.verify(NEW)


@pytest.mark.parametrize(
    "jobs",
    [
        JOBS[:-1],
        JOBS + [JOB],
        JOBS[:1] + JOBS[2:],
        [JOBS[0] | {"conclusion": "skipped"}, *JOBS[1:]],
        JOBS[:-1] + [JOB | {"head_sha": OLD}],
        JOBS[:-1] + [JOB | {"run_attempt": 1}],
        JOBS[:-1] + [JOB | {"run_id": 222}],
    ],
)
def test_missing_skipped_or_cross_attempt_checks_fail(jobs):
    checks = {"total_count": len(jobs), "jobs": jobs}
    with patch.object(release, "fetch", side_effect=[RUNS, checks]), pytest.raises(RuntimeError):
        release.verify(NEW)


@pytest.mark.parametrize(
    "tail",
    [
        [{"total_count": 1, "workflow_runs": [RUN | {"run_attempt": 3}]}],
        [RUNS, TIP | {"object": {"type": "commit", "sha": OLD}}],
        [RUNS | {"total_count": 2}],
        [TimeoutError()],
    ],
)
def test_head_move_or_ci_rerun_during_verification_fails(tail):
    with (
        patch.object(release, "fetch", side_effect=[RUNS, CHECKS, *tail]),
        pytest.raises((RuntimeError, TimeoutError)),
    ):
        release.verify(NEW)


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("web/../../escape", tarfile.REGTYPE),
        ("/web/server.js", tarfile.REGTYPE),
        ("web/node_modules/link", tarfile.SYMTYPE),
        ("python/bin/python3.13", tarfile.LNKTYPE),
        ("web/fifo", tarfile.FIFOTYPE),
        (".ci-main", tarfile.REGTYPE),
    ],
)
def test_archive_cannot_install_links_special_files_or_own_proof(tmp_path, name, kind):
    src = io.BytesIO()
    with tarfile.open(fileobj=src, mode="w") as archive:
        item = tarfile.TarInfo(name)
        item.type = kind
        item.linkname = "/outside"
        archive.addfile(item)
    src.seek(0)
    with pytest.raises(RuntimeError):
        release.unpack(src, tmp_path)
    assert not list(tmp_path.iterdir())


def seeded(tree):
    files = [tree / "perlimen_lite" / name for name in ("migrate.py", "database.py")]
    for domain in ("events", "media", "users", "social"):
        root = tree / release.PACKAGES / domain / "migrations"
        files.extend([root / "env.py", root / "versions/0001.py"])
    for file in files:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("unchanged")


@pytest.fixture
def host(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "HOST", tmp_path)
    monkeypatch.setattr(release, "protected_release", lambda path: None)
    monkeypatch.setattr(release, "public_health", lambda: None)
    current = tmp_path / "releases" / OLD
    seeded(current)
    (tmp_path / "current").symlink_to(current)
    return current


def test_legacy_interpreter_links_are_confined_and_releases_cannot_be_writable(
    tmp_path, monkeypatch
):
    original = Path.lstat
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda path: SimpleNamespace(st_mode=original(path).st_mode, st_uid=0),
    )
    tree = tmp_path / "release"
    tree.mkdir(mode=0o755)
    binary = tree / "python3.13"
    binary.touch(mode=0o755)
    link = tree / "python"
    link.symlink_to(binary.name)
    release.protected_release(tree)
    binary.chmod(0o775)
    with pytest.raises(RuntimeError, match="Unsafe release entry"):
        release.protected_release(tree)
    binary.chmod(0o755)
    link.unlink()
    link.symlink_to(tmp_path)
    with pytest.raises(RuntimeError, match="Unsafe release entry"):
        release.protected_release(tree)
    link.unlink()
    link.symlink_to(binary.name)
    (tree / ".ci-main").touch(mode=0o644)
    with pytest.raises(RuntimeError, match="Unsafe release entry"):
        release.protected_release(tree)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ExecStart", f"{{ path={release.HOST}/current/python/bin/python3.13 }}"),
        ("User", "root"),
        ("NoNewPrivileges", "no"),
        ("ProtectSystem", "off"),
    ],
)
def test_refuse_privileged_runtime_or_release_backed_backup(name, value):
    def prop(unit, key):
        if key == name:
            return value
        return {
            "ExecStart": "{ path=/usr/bin/python3 }",
            "User": "perlimen-public",
            "NoNewPrivileges": "yes",
            "ProtectSystem": "strict",
        }[key]

    with patch.object(release, "prop", side_effect=prop), pytest.raises(RuntimeError):
        release.check_units()


def test_same_sha_only_checks_running_version(host):
    with patch.object(release, "healthy") as health, patch.object(release, "candidate") as build:
        release.deploy(OLD)
    health.assert_called_once_with(host)
    build.assert_not_called()


def test_public_outage_before_build_keeps_current(host):
    with (
        patch.object(release, "healthy"),
        patch.object(release, "public_health", side_effect=TimeoutError),
        patch.object(release, "candidate") as build,
        pytest.raises(TimeoutError),
    ):
        release.deploy(NEW)
    build.assert_not_called()
    assert release.linked("current") == host


def test_stalled_worker_is_unprivileged_and_terminated_before_switch(host, monkeypatch):
    monkeypatch.setenv("SUDO_UID", "1001")
    alarm = release.signal.SIGALRM
    before = release.signal.getsignal(alarm)
    with (
        patch.object(release.pwd, "getpwuid", return_value=SimpleNamespace(pw_gid=1002)),
        patch.object(release.sp, "Popen") as start,
        patch.object(release.os, "killpg") as kill,
        patch.object(
            release, "unpack", side_effect=lambda *args: release.signal.raise_signal(alarm)
        ),
        pytest.raises(TimeoutError, match="25 minutes"),
    ):
        start.return_value.__enter__.return_value.pid = 1234
        release.candidate(NEW, OLD, host.parent)
    kwargs = start.call_args.kwargs
    assert (kwargs["user"], kwargs["group"], kwargs["extra_groups"]) == (1001, 1002, [])
    assert kwargs["env"] == release.BASE_ENV
    assert kwargs["start_new_session"]
    kill.assert_called_once_with(1234, release.signal.SIGKILL)
    assert release.signal.getsignal(alarm) is before
    assert release.linked("current") == host


def test_adopt_untracked_baseline_once_and_record_proof(host):
    with (
        patch.object(release, "healthy"),
        patch.object(release, "verify", return_value=(123, 2)),
        patch.object(
            release, "candidate", side_effect=lambda sha, base, stage: seeded(stage)
        ) as build,
        patch.object(release, "activate", side_effect=lambda tree: release.point("current", tree)),
    ):
        release.deploy(NEW, [OLD, BASE])
        assert build.call_args.args[:2] == (NEW, BASE)
        assert release.linked("previous") == host
        assert (release.linked("current") / ".ci-main").read_text().split() == [NEW, "123", "2"]
        with pytest.raises(RuntimeError, match="adoption"):
            release.deploy(BASE, [NEW, OLD])
        assert build.call_count == 1


@pytest.mark.parametrize("second", [(123, 3), TimeoutError()])
def test_changed_proof_during_build_does_not_stop_services(host, second):
    with (
        patch.object(release, "healthy"),
        patch.object(release, "verify", side_effect=[(123, 2), second]),
        patch.object(release, "candidate", side_effect=lambda sha, base, stage: seeded(stage)),
        patch.object(release, "systemctl") as systemctl,
        pytest.raises((RuntimeError, TimeoutError)),
    ):
        release.deploy(NEW)
    systemctl.assert_not_called()
    assert release.linked("current") == host
    assert list(host.parent.iterdir()) == [host]


def test_changed_migration_never_switches(host):
    new = host.parent / NEW
    seeded(new)
    (new / release.PACKAGES / "users/migrations/versions/0002.py").write_text("new")
    with patch.object(release, "activate") as start, pytest.raises(RuntimeError, match="Migration"):
        release.switch(host, new)
    start.assert_not_called()
    assert release.linked("current") == host


@pytest.mark.parametrize("failed_step", ["stale migration", "readiness"])
def test_failed_rollout_restores_and_verifies_previous_release(host, failed_step):
    new = host.parent / NEW
    seeded(new)
    first = "old" if failed_step == "stale migration" else "new"
    props = ["old", first]
    if first == "new":
        props.extend(["success", "0"])
    props.extend([first, "restored", "success", "0"])
    checks = [RuntimeError("unhealthy"), None] if first == "new" else [None]
    with (
        patch.object(release, "prop", side_effect=props),
        patch.object(release, "systemctl") as systemctl,
        patch.object(release, "healthy", side_effect=checks) as healthy,
        pytest.raises(RuntimeError, match="migration|unhealthy"),
    ):
        release.switch(host, new)
    assert (
        systemctl.call_args_list
        == [call("stop", release.WEB, release.API), call("start", release.WEB)] * 2
    )
    assert healthy.call_args == call(host)
    assert release.linked("current") == host


def test_public_only_failure_keeps_locally_healthy_selection_and_reports_failure(host):
    new = host.parent / NEW
    seeded(new)
    with (
        patch.object(
            release, "activate", side_effect=lambda tree: release.point("current", tree)
        ) as start,
        patch.object(release, "healthy") as health,
        patch.object(release, "public_health", side_effect=TimeoutError("WAN")),
        pytest.raises(RuntimeError, match="Kept locally healthy.*WAN"),
    ):
        release.switch(host, new)
    start.assert_called_once_with(new)
    health.assert_called_once_with(new)
    assert release.linked("current") == new
    assert release.linked("previous") == host


def test_public_and_local_failure_restores_compatible_release_once(host):
    new = host.parent / NEW
    prior = host.parent / BASE
    seeded(new)
    seeded(prior)
    release.point("previous", prior)
    with (
        patch.object(
            release, "activate", side_effect=lambda tree: release.point("current", tree)
        ) as start,
        patch.object(release, "healthy", side_effect=RuntimeError("local")),
        patch.object(
            release, "public_health", side_effect=[RuntimeError("public"), None]
        ) as public,
        pytest.raises(RuntimeError, match="local"),
    ):
        release.switch(host, new)
    assert start.call_args_list == [call(new), call(host)]
    assert public.call_count == 2
    assert release.linked("current") == host
    assert release.linked("previous") == prior


def test_interrupted_stop_starts_existing_selection_without_another_stop(host):
    new = host.parent / NEW
    seeded(new)
    with (
        patch.object(release, "prop", return_value="before"),
        patch.object(release, "systemctl", side_effect=[InterruptedError, ""]) as ctl,
        patch.object(release, "healthy") as health,
        pytest.raises(InterruptedError),
    ):
        release.switch(host, new)
    assert ctl.call_args_list == [
        call("stop", release.WEB, release.API),
        call("start", release.WEB),
    ]
    health.assert_called_once_with(host)
    assert release.linked("current") == host


def test_ship_waits_for_exact_main_without_forwarding_operator_credentials(monkeypatch):
    monkeypatch.setattr(release, "INSTALLED", controller)
    monkeypatch.setenv("GH_TOKEN", "synthetic")
    pending = {"workflow_runs": [RUN | {"status": "queued", "conclusion": None}]}
    with (
        patch.object(release, "gh", side_effect=[TIP, pending, TIP, RUNS]),
        patch.object(release.os, "geteuid", return_value=1000),
        patch.object(release.time, "sleep") as pause,
        patch.object(release.sp, "run") as sudo,
    ):
        release.ship(NEW, None)
    pause.assert_called_once_with(15)
    sudo.assert_called_once_with(
        ["/usr/bin/sudo", "-n", "/usr/bin/python3", "-I", str(controller), "deploy", NEW],
        env=release.BASE_ENV,
        check=True,
    )
    assert "GH_TOKEN" not in release.BASE_ENV


@pytest.mark.parametrize(
    "responses",
    [
        [TIP | {"object": {"sha": OLD}}],
        [TIP, {"workflow_runs": [RUN | {"conclusion": "failure"}]}],
        [TIP, {"workflow_runs": []}],
    ],
)
def test_ship_stops_on_moved_main_failed_ci_or_timeout(monkeypatch, responses):
    monkeypatch.setattr(release, "INSTALLED", controller)
    with (
        patch.object(release, "gh", side_effect=responses),
        patch.object(release.os, "geteuid", return_value=1000),
        patch.object(release.time, "monotonic", side_effect=[0, 1800]),
        patch.object(release.sp, "run") as sudo,
        pytest.raises(RuntimeError),
    ):
        release.ship(NEW, None)
    sudo.assert_not_called()
