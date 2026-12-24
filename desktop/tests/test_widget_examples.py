"""The example modules in widgets/: within the limits, unchanged, licensed, and no host that is not listed."""
import hashlib, importlib.util, json, pathlib, re, tempfile, unittest, zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2] / "widgets"
spec = importlib.util.spec_from_file_location("widget_pack", ROOT / "pack.py")
pack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pack)

FREE = {"MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Apache-2.0", "CC0-1.0", "BSL-1.0"}
PERMISSIONS = {"state", "keys", "volume", "launch", "climate", "climate.set"}
HOST = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9-]+)+"
CODE = {".js", ".mjs", ".css", ".njk", ".html", ".svg"}


def blob(data):                       # git's name for a file's content: the same as in the module's own repository
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def hosts_in(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"/\*.*?\*/|<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"(?<![:\"'`])//(?!%s).*" % HOST, "", text)                   # // comments, not "//host/..."
    text = re.sub(r"^\s*//.*", "", text, flags=re.M)
    found = {m.lower() for m in re.findall(r"(?:https?:|wss?:|[\"'`(])//(%s)" % HOST, text, re.I)}
    return found - {"www.w3.org"}                                               # XML namespaces, never fetched


class Examples(unittest.TestCase):
    def setUp(self):
        self.modules = pack.catalog()

    def folder(self, e):
        return ROOT / "examples" / e["module"]

    def test_the_app_has_the_same_files(self):
        app = ROOT.parent / "desktop" / "mm" / "modules"
        for e in (ROOT / "examples").rglob("*"):
            if e.is_file() and "__pycache__" not in e.parts:
                self.assertEqual(e.read_bytes(), (app / e.relative_to(ROOT / "examples")).read_bytes(), e.name)

    def test_records(self):
        names = [e["module"].lower() for e in self.modules]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual({p.name for p in (ROOT / "examples").iterdir() if p.is_dir()}, {e["module"] for e in self.modules})
        for e in self.modules:
            with self.subTest(e["module"]):
                self.assertRegex(e["module"], r"^[A-Za-z0-9._-]{1,64}$")
                self.assertRegex(e["commit"], r"^[0-9a-f]{40}$")
                self.assertRegex(e["repo"], r"^https://github\.com/[^/]+/[^/]+$")
                self.assertTrue(e["height"] == 0 or 40 <= e["height"] <= 400)
                self.assertLessEqual(set(e["permissions"]), PERMISSIONS)
                for h in e["hosts"]:
                    self.assertRegex(h, "^%s$" % HOST)
                for lang in ("en", "ru"):
                    self.assertTrue(e["title"][lang])
                    self.assertIsInstance(e["config"][lang], dict)

    def test_is_a_module_without_a_server_part(self):
        for e in self.modules:
            with self.subTest(e["module"]):
                main = (self.folder(e) / (e["module"] + ".js")).read_text(encoding="utf-8")
                self.assertRegex(main, r"Module\.register\(\s*[\"']%s[\"']" % re.escape(e["module"]))
                self.assertFalse([f for f in e["files"] if "node_helper" in f or "node_modules" in f])

    def test_files_are_the_upstream_ones(self):
        for e in self.modules:
            here = {p.relative_to(self.folder(e)).as_posix(): p for p in self.folder(e).rglob("*") if p.is_file()}
            with self.subTest(e["module"]):
                self.assertEqual(set(here), set(e["files"]) | set(e["addedLicenses"]) | {"SOURCE.md"})
                self.assertIn(e["commit"], here["SOURCE.md"].read_text(encoding="utf-8"))
                for rel in e["files"]:
                    p = here[rel]
                    self.assertFalse(p.is_symlink(), rel)
                    self.assertEqual(blob(p.read_bytes()), e["files"][rel], rel)

    def test_licences(self):
        notices = (ROOT.parent / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
        for e in self.modules:
            with self.subTest(e["module"]):
                self.assertIn(e["license"], FREE)
                texts = [self.folder(e) / f for f in [e["licenseFile"], *e["addedLicenses"]] if f]
                self.assertTrue(texts)
                for t in texts:
                    self.assertIn("permission is hereby granted", " ".join(t.read_text(encoding="utf-8").lower().split()))
                self.assertTrue(e["module"] in notices, "not in THIRD-PARTY-NOTICES.md")
                self.assertTrue(e["commit"][:7] in notices, "commit not in THIRD-PARTY-NOTICES.md")

    def test_no_unlisted_host(self):
        for e in self.modules:
            known = set(e["hosts"]) | set(e["hostsNotNeeded"])
            for rel in e["files"]:
                if pathlib.PurePosixPath(rel).suffix.lower() in CODE:
                    with self.subTest(module=e["module"], file=rel):
                        self.assertLessEqual(hosts_in(self.folder(e) / rel), known)

    def test_host_search_finds_hosts(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "x.js"
            f.write_text('// see https://a.example.com\nfetch("https://b.example.com/x"); load("//c.example.com/y.js"); /* http://d.example.com */\n'
                         "x = `http://e.example.com/${y}`; // https://f.example.com\n", encoding="utf-8")
            self.assertLessEqual({"b.example.com", "c.example.com", "e.example.com"}, hosts_in(f))
            self.assertFalse({"a.example.com", "d.example.com"} & hosts_in(f))

    def test_zips(self):
        with tempfile.TemporaryDirectory() as d:
            for e in self.modules:
                with self.subTest(e["module"]):
                    target = pack.pack(e, d)
                    first = target.read_bytes()
                    self.assertEqual(first, pack.pack(e, d).read_bytes())
                    self.assertLessEqual(len(first), 5 * 1024 * 1024)
                    with zipfile.ZipFile(target) as z:
                        infos = z.infolist()
                        self.assertLessEqual(len(infos), 200)
                        self.assertLessEqual(sum(i.file_size for i in infos), 20 * 1024 * 1024)
                        for i in infos:
                            self.assertTrue(i.filename.startswith(e["module"] + "/"))
                            self.assertNotIn("..", i.filename.split("/"))
                            self.assertNotIn("\\", i.filename)
                        self.assertTrue(any("LICENSE" in i.filename.upper() for i in infos))


class Runtime(unittest.TestCase):
    RT = ROOT / "mm-runtime"

    def test_page_and_vendor_files_exist(self):
        page = (self.RT / "index.html").read_text(encoding="utf-8")
        refs = re.findall(r'(?:src|href)="([^"]+)"', page)
        refs += re.findall(r'"((?:vendor|runtime)/[^"]+)"', (self.RT / "runtime" / "main.js").read_text(encoding="utf-8"))
        self.assertGreater(len(refs), 10)
        for r in refs:
            self.assertTrue((self.RT / r).is_file(), r)

    def test_css_finds_its_fonts(self):
        for css in (self.RT / "vendor").rglob("*.css"):
            for url in re.findall(r"url\([\"']?([^)\"']+)", css.read_text(encoding="utf-8")):
                if re.search(r"\.woff2?$", url):                  # the .eot, .ttf and .svg ones are for old browsers
                    self.assertTrue((css.parent / re.sub(r"[?#].*", "", url)).resolve().is_file(), "%s: %s" % (css.name, url))

    def test_licences(self):
        for n in ("MagicMirror", "moment", "moment-timezone", "nunjucks", "croner", "suncalc", "fontawesome", "weathericons"):
            self.assertGreater((self.RT / "licenses" / (n + ".txt")).stat().st_size, 500, n)

    def test_size(self):
        size = sum(p.stat().st_size for d in ("runtime", "vendor", "licenses") for p in (self.RT / d).rglob("*") if p.is_file())
        self.assertLess(size, 1750000)                       # 1.3 MB of libraries, 0.4 MB of words in 31 languages


if __name__ == "__main__":
    unittest.main()
