import runpy
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sync = runpy.run_path(str(Path(__file__).resolve().parents[1] / "public_credentials.py"))


class SyncTest(unittest.TestCase):
    def test_scope_and_completeness(self):
        project = str(uuid4())
        record = {"name": "perlimen-public", "id": project}
        self.assertEqual(sync["project_id"]([record]), project)
        with self.assertRaises(ValueError):
            sync["project_id"]([record, record])
        rows = [dict(key=k, value=secrets.token_hex(32), projectId=project) for k in sync["KEYS"]]
        self.assertEqual(set(sync["select"](rows, project)), sync["KEYS"])
        smtp = dict(key=sync["SMTP"], value="re_" + secrets.token_hex(18), projectId=project)
        self.assertEqual(sync["select"]([*rows, smtp], project)[sync["SMTP"]], smtp["value"])
        for invalid in [
            [*rows, dict(smtp, key="UNRELATED")],
            [*rows, dict(smtp, value=secrets.token_hex(32))],
            [*rows, smtp, smtp],
            rows[:-1],
            [*rows, rows[0]],
            [dict(rows[0], projectId=str(uuid4())), *rows[1:]],
        ]:
            with self.assertRaises(ValueError):
                sync["select"](invalid, project)

    def test_failed_encryption_preserves_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "old").mkdir()
            (root / "current").symlink_to("old")
            with patch("subprocess.run", side_effect=OSError), self.assertRaises(OSError):
                sync["install"](dict.fromkeys(sync["KEYS"], "test"), root)
            self.assertEqual((root / "current").readlink(), Path("old"))
            self.assertEqual({p.name for p in root.iterdir()}, {"old", "current"})
            (root / "old" / sync["SMTP"]).touch()
            with self.assertRaisesRegex(ValueError, "remove an installed SMTP"):
                sync["install"](dict.fromkeys(sync["KEYS"], "test"), root)
