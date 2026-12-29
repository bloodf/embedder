"""The built wheel: expected files, valid RECORD, metadata, no dynamic code execution, and that it imports and
registers its capabilities under a fake `orca`."""

import ast
import base64
import hashlib
import re
import sys
import tempfile
import tomllib
import unittest
import unittest.mock
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import build  # noqa: E402
import fake_orca  # noqa: E402

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
DIST_INFO = "embedder-%s.dist-info/" % PROJECT["version"]
FOUNDATION = ROOT / "ui" / "node_modules" / "@orca-plugins" / "ui-foundation"
LICENCES = {
    "LICENSE": ROOT / "LICENSE",
    "NOTICE.md": ROOT / "NOTICE.md",
    "Orca-UI-Foundation.txt": FOUNDATION / "LICENSE",
    "Three.txt": ROOT / "ui" / "licenses" / "Three.txt",
    **{name + ".txt": FOUNDATION / "licenses" / (name + ".txt")
       for name in ("AriaHidden", "Clsx", "FloatingUI", "Lucide", "Manrope", "Ohash", "RekaUI",
                    "TailwindCSS", "TailwindMerge", "TanStackVirtual", "Vue", "VueUse")},
}
EXPECTED = {"embedder/%s.py" % n for n in ("__init__", "_assets") + build.MODULES} | {"embedder/app.html"} | {
    DIST_INFO + n for n in ("METADATA", "WHEEL", "RECORD", "top_level.txt",
                            *("licenses/" + n for n in LICENCES))}
# (?<![.\w]): a JS method call such as RegExp .exec( in the embedded page is not Python exec().
FORBIDDEN = re.compile(r"(?<![.\w])exec\(|(?<![.\w])eval\(|__import__|importlib")
MAX_PY_BYTES = 150_000   # Orca Cloud review rejects files over 150 kB
DYNAMIC_BUILTINS = {"exec", "eval", "compile", "__import__"}


class WheelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = build.build(out_dir=Path(tempfile.mkdtemp()))
        cls.zip = zipfile.ZipFile(cls.path)
        cls.addClassCleanup(cls.zip.close)

    def read(self, name):
        return self.zip.read(name).decode("utf-8")

    def test_every_python_file_stays_under_the_orca_cloud_review_limit(self):
        """Orca Cloud review rejects files over 150 kB; _assets.py grows with the icon and the notices."""
        for info in self.zip.infolist():
            if info.filename.endswith(".py"):
                self.assertLess(info.file_size, MAX_PY_BYTES, info.filename)

    def test_every_source_module_is_packed(self):
        sources = {p.stem for p in (ROOT / "src" / "embedder").glob("*.py")} - {"plugin"}
        self.assertEqual(sources, set(build.MODULES))

    def test_plugin_code_carries_every_bundled_licence(self):
        """OrcaSlicer installs the package; the licence notices of what the page bundles ride in _assets.py too."""
        tree = ast.parse(self.read("embedder/_assets.py"))
        (notices,) = [ast.literal_eval(n.value) for n in tree.body
                      if isinstance(n, ast.Assign) and [t.id for t in n.targets] == ["THIRD_PARTY_NOTICES"]]
        self.assertEqual(set(notices), {Path(name).stem for name in LICENCES})
        for name, path in LICENCES.items():
            expected = path.read_bytes()
            self.assertTrue(expected.strip(), name)
            self.assertEqual(self.zip.read(DIST_INFO + "licenses/" + name), expected, name)
            self.assertEqual(notices[Path(name).stem].encode("utf-8"), expected, name)

    def test_missing_or_empty_notice_stops_build(self):
        with tempfile.TemporaryDirectory() as tmp, unittest.mock.patch.object(build, "ROOT", Path(tmp)):
            root = Path(tmp)
            (root / "pyproject.toml").write_bytes((ROOT / "pyproject.toml").read_bytes())
            for source in LICENCES.values():
                target = root / source.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source.read_bytes())
            for name, source in LICENCES.items():
                target = root / source.relative_to(ROOT)
                for content in (None, b"", b"  \n"):
                    with self.subTest(name=name, content=content):
                        if content is None:
                            target.unlink()
                        else:
                            target.write_bytes(content)
                        with self.assertRaisesRegex(SystemExit, "Missing or empty " + re.escape(name)):
                            build.build(root / "dist")
                        self.assertFalse((root / "dist").exists())
                target.write_bytes(source.read_bytes())

    def test_exact_file_list(self):
        self.assertEqual(set(self.zip.namelist()), EXPECTED)
        self.assertEqual(len(self.zip.namelist()), len(EXPECTED))

    def test_page_over_the_webview2_limit_fails_the_build(self):
        self.assertEqual(build.PAGE_LIMIT, 1_415_577)
        with unittest.mock.patch.object(build, "page_html", return_value="x" * (build.PAGE_LIMIT + 1)):
            with self.assertRaisesRegex(SystemExit, "1415578 bytes, over the 1415577-byte limit"):
                build.wheel_files(PROJECT, build.licence_files())

    def test_record_hashes_and_sizes(self):
        rows = {}
        for line in self.read(DIST_INFO + "RECORD").splitlines():
            name, digest, size = line.rsplit(",", 2)
            rows[name] = (digest, size)
        self.assertEqual(set(rows), EXPECTED)
        self.assertEqual(rows[DIST_INFO + "RECORD"], ("", ""))
        for name in EXPECTED - {DIST_INFO + "RECORD"}:
            data = self.zip.read(name)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            self.assertEqual(rows[name], ("sha256=" + digest, str(len(data))), name)

    def test_metadata_and_wheel_files(self):
        meta = dict(line.split(": ", 1) for line in self.read(DIST_INFO + "METADATA").splitlines() if ": " in line)
        self.assertEqual(meta["Name"], "embedder")
        self.assertEqual(meta["Version"], PROJECT["version"])
        self.assertEqual(meta["License"], PROJECT["license"])
        self.assertNotIn("Requires-Dist", self.read(DIST_INFO + "METADATA"))
        wheel = self.read(DIST_INFO + "WHEEL")
        for line in ("Wheel-Version: 1.0", "Root-Is-Purelib: true", "Tag: py3-none-any"):
            self.assertIn(line, wheel.splitlines())
        self.assertEqual(self.read(DIST_INFO + "top_level.txt").strip(), "embedder")

    def test_version_matches_pyproject(self):
        self.assertIn("VERSION = %r" % PROJECT["version"], self.read("embedder/__init__.py"))

    def test_imports_are_package_relative(self):
        names = "|".join(build.MODULES)
        for name in (n for n in EXPECTED if n.endswith(".py") and not n.endswith("_assets.py")):
            text = self.read(name)
            self.assertIsNone(re.search(r"(?m)^\s*(import (%s)\b|from (%s) import)" % (names, names), text), name)

    def test_no_dynamic_execution(self):
        for name in (n for n in EXPECTED if n.endswith(".py")):
            text = self.read(name)
            self.assertIsNone(FORBIDDEN.search(text), name)
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, DYNAMIC_BUILTINS, name)

    def test_loads_and_registers_under_fake_orca(self):
        orca = fake_orca.install_orca()
        orca.registered.clear()
        ns = fake_orca.load_wheel(self.path)
        ns["Embedder"]().register_capabilities()
        self.assertEqual([c.__name__ for c in orca.registered], ["EmbedderPage"])
        self.assertEqual(orca.permissions, [{"threading": True}])
        page = ns["EmbedderPage"]().get_ui()
        self.assertIn("<title>", page)   # the page, read from embedder/app.html inside the zipped wheel
        self.assertNotIn("__BOOT__", page)
        self.assertNotIn("__ICONS__", page)

    def test_reproducible(self):
        again = build.build(out_dir=Path(tempfile.mkdtemp()))
        self.assertEqual(again.read_bytes(), self.path.read_bytes())

    def test_sha256sums(self):
        line = (self.path.parent / "SHA256SUMS").read_text("utf-8").strip()
        self.assertEqual(line, "%s  embedder_any.whl" % hashlib.sha256(self.path.read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
