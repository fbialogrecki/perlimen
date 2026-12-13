import io
import runpy
import subprocess as sp
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

backup = runpy.run_path(str(Path(__file__).resolve().parents[1] / "public_backup.py"))
verify = backup["verify_media"]


def test_refuse_unpaired_media(tmp_path):
    blob = tmp_path / "asset.original"
    expected = {blob.name: 3}
    with pytest.raises(ValueError):
        verify(tmp_path, expected)
    blob.write_bytes(b"abc")
    blob.chmod(0o600)
    verify(tmp_path, expected)
    with pytest.raises(ValueError):
        verify(tmp_path, {blob.name: 4})
    with pytest.raises(ValueError):
        verify(tmp_path, {})
    blob.unlink()
    blob.symlink_to(tmp_path)
    with pytest.raises(ValueError):
        verify(tmp_path, expected)


def test_latest_backup_must_be_recent_complete_and_utc():
    now = datetime(2026, 12, 13, 18, tzinfo=UTC)
    age = backup["archive_age"]
    assert age("public-20261212T120000Z", now) == timedelta(hours=30)
    for name in (
        "",
        "public-20261213T180000Z.checkpoint",
        "public-20261213T180001Z",
        "public-20261212T115959Z",
    ):
        with pytest.raises(ValueError):
            age(name, now)


def test_unpack_media_and_dump_without_following_archive_paths(tmp_path):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        root = tarfile.TarInfo("media")
        root.type, root.mode = tarfile.DIRTYPE, 0o700
        tar.addfile(root)
        for name, value in (
            ("database.dump", b"dump"),
            ("release", b"a" * 40 + b"\n"),
            ("ledger.json", b"{}"),
            ("media/blob.original", b"abc"),
        ):
            item = tarfile.TarInfo(name)
            item.size, item.mode = len(value), 0o600
            tar.addfile(item, io.BytesIO(value))
    with patch("tempfile.TemporaryFile", side_effect=lambda **_: io.BytesIO()):
        data.seek(0)
        with tarfile.open(fileobj=data, mode="r|") as archive:
            dump = io.BytesIO()
            assert backup["unpack"](archive, dump) == ({}, {"blob.original": 3})
            assert dump.getvalue() == b"dump"
        data.seek(0)
        with tarfile.open(fileobj=data, mode="a") as tar:
            link = tarfile.TarInfo("media/link")
            link.type, link.linkname = tarfile.SYMTYPE, str(tmp_path)
            tar.addfile(link)
        data.seek(0)
        with (
            tarfile.open(fileobj=data, mode="r|") as archive,
            pytest.raises(ValueError, match="Unsafe"),
        ):
            backup["unpack"](archive, io.BytesIO())


def test_failed_drill_never_prunes_or_compacts(tmp_path):
    create = backup["backup"]
    drill = Mock(side_effect=RuntimeError("restore failed"))
    simulated = {
        "DISK": Mock(),
        "DB": tmp_path,
        "MEDIA": tmp_path,
        "capture": Mock(),
        "verify_archive": drill,
    }
    with (
        patch.dict(create.__globals__, simulated),
        patch("tempfile.TemporaryDirectory") as tmp,
        patch.object(sp, "run") as run,
        pytest.raises(RuntimeError, match="restore failed"),
    ):
        tmp.return_value.__enter__.return_value = tmp_path
        create()
    assert [call.args[0][:2] for call in run.call_args_list] == [["borg", "create"]]
    drill.assert_called_once()
