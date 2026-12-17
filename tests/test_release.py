"""Negative tests for the release gate, including tests from an unpacked tarball."""
from io import BytesIO
from pathlib import Path
import runpy
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
GATE = runpy.run_path(str(ROOT / "scripts/package-release.py"))


class Release(unittest.TestCase):
    def test_reviewed_manifest(self):
        files = (ROOT / GATE["LIST"]).read_text().splitlines()
        self.assertEqual(len(files), len(set(files)))
        for name in files:
            with self.subTest(name=name):
                self.assertTrue((ROOT/name).is_file())
                self.assertIsNone(GATE["BLOCKED"].search((ROOT/name).read_bytes()))

    def test_unapproved_files_and_identifier_leaks(self):
        for name, body, approved in [
            ("notes.md", b"unlisted", False),
            ("portal/src/index.html", b"external", True),
            ("bin/lab-portal-sync", b"external", True),
            ("bin/lab-node", b"host", True),
            ("bin/lab-migrate", b"host", True),
            ("skills/lab-site/SKILL.md", b"optional", True),
            (".antigravity/config.json", b"{}", True),
            (".pi-release.json", b"{}", True),
            ("lab.env.personal", b"configured", True),
            ("roles/assistant.md", b"local", True),
            ("skills/custom/SKILL.md", b"private", True),
            ("profiles/cluster.env", b"custom", True),
            ("portal/.openai/hosting.json", b"{}", True),
            ("bin/lab", b"/home" + b"/person/private", True),
            ("bin/lab", b"https://" + b"private.example.chatgpt.site", True),
            ("bin/lab", b"appgprj_" + b"0" * 24, True),
            ("bin/lab", b"api_key=" + b'"privateexample"', True),
            ("bin/lab", b"xoxb-" + b"a"*32, True),
        ]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/"test.tar.gz"
                with tarfile.open(path, "w:gz") as out:
                    entry = tarfile.TarInfo("PI-simulator/" + name)
                    entry.size = len(body)
                    out.addfile(entry, BytesIO(body))
                with self.assertRaisesRegex(ValueError,"Unapproved|Unexpected local|Possible private"):
                    GATE["verify"](path, [name] if approved else [])
