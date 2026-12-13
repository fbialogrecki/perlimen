import runpy
from pathlib import Path

import pytest

verify = runpy.run_path(str(Path(__file__).resolve().parents[1] / "public_backup.py"))[
    "verify_media"
]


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
