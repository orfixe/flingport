"""Bundled-module catalog schema: v1 still loads, v2 kind/offline, unknown fields ignored."""
import json, os, tempfile, unittest

import fling_widgets as W

MINI = (
    "MMM-FlingPortNow", "MMM-FlingPortBreak", "MMM-FlingPortVolume",
    "MMM-FlingPortMute",
    "MMM-FlingPortChannels", "MMM-FlingPortHome", "MMM-FlingPortBack",
    "MMM-FlingPortPlay", "MMM-FlingPortVolStep", "MMM-FlingPortInfo",
    "MMM-FlingPortSource", "MMM-FlingPortSleep", "MMM-FlingPortTools", "MMM-FlingPortAgent",
)


class CatalogSchema(unittest.TestCase):
    def test_v1_catalog_still_loads(self):
        doc = {"v": 1, "modules": [
            {"module": "weather", "title": {"en": "Weather"}, "hosts": ["api.example.com"],
             "height": 0, "config": {"en": {"a": 1}}},
            {"module": "MMM-WiFiPassword", "title": {"en": "Wi-Fi"}, "hosts": [],
             "height": 0, "config": {"en": {}}},
        ]}
        mods = W.read_catalog(doc)
        self.assertEqual([m["module"] for m in mods], ["weather", "MMM-WiFiPassword"])
        self.assertNotIn("kind", mods[0])
        self.assertNotIn("offline", mods[0])

    def test_v1_missing_v_still_loads(self):
        mods = W.read_catalog({"modules": [{"module": "A", "title": {"en": "A"}, "config": {"en": {}}}]})
        self.assertEqual([m["module"] for m in mods], ["A"])

    def test_v2_with_kind_miniapp_and_module_loads(self):
        doc = {"v": 2, "modules": [
            {"module": "MMM-Keys", "kind": "module", "title": {"en": "Keys"}, "hosts": [],
             "height": 0, "config": {"en": {}}},
            {"module": "MMM-Now", "kind": "miniapp", "offline": True, "title": {"en": "Now"},
             "hosts": [], "height": 0, "config": {"en": {}}},
        ]}
        mods = {m["module"]: m for m in W.read_catalog(doc)}
        self.assertEqual(mods["MMM-Keys"]["kind"], "module")
        self.assertEqual(mods["MMM-Now"]["kind"], "miniapp")
        self.assertTrue(mods["MMM-Now"]["offline"])

    def test_unknown_fields_ignored(self):
        doc = {"v": 2, "futureRoot": True, "modules": [
            {"module": "MMM-Now", "kind": "miniapp", "offline": True, "extraField": 42,
             "title": {"en": "Now"}, "hosts": [], "height": 0, "config": {"en": {}},
             "brandNew": {"x": 1}},
        ]}
        mods = W.read_catalog(doc)
        self.assertEqual(len(mods), 1)
        self.assertEqual(mods[0]["module"], "MMM-Now")
        self.assertEqual(mods[0]["kind"], "miniapp")
        self.assertTrue(mods[0]["offline"])
        # Reader keeps the raw entry; bundled_start only surfaces known start keys.
        start = self._start_from_entry(mods[0], "en")
        self.assertEqual(start["kind"], "miniapp")
        self.assertTrue(start["offline"])
        self.assertNotIn("extraField", start)
        self.assertNotIn("brandNew", start)

    def test_unsupported_v_rejected(self):
        self.assertEqual(W.read_catalog({"v": 3, "modules": [{"module": "A"}]}), [])
        self.assertEqual(W.read_catalog({"v": "2", "modules": [{"module": "A"}]}), [])
        self.assertEqual(W.read_catalog(None), [])
        self.assertEqual(W.read_catalog([]), [])

    def test_load_catalog_file_roundtrip(self):
        doc = {"v": 1, "modules": [{"module": "MMM-Demo", "title": {"en": "Demo"},
                                    "hosts": [], "height": 10, "config": {"en": {"n": 1}}}]}
        path = os.path.join(tempfile.mkdtemp(prefix="fling-cat-"), "catalog.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f)
        mods = W.load_catalog(path)
        self.assertEqual(len(mods), 1)
        self.assertEqual(mods[0]["module"], "MMM-Demo")
        self.assertEqual(W.load_catalog(path + ".missing"), [])

    def test_own_json_miniapps_are_kind_miniapp_offline(self):
        path = os.path.join(W.assets(), "modules", "own.json")
        mods = {m["module"]: m for m in W.load_catalog(path)}
        for name in MINI:
            self.assertIn(name, mods, name)
            self.assertEqual(mods[name].get("kind"), "miniapp", name)
            self.assertIs(mods[name].get("offline"), True, name)
            self.assertEqual(mods[name].get("hosts"), [], name)

    def test_own_json_other_flingport_are_kind_module(self):
        path = os.path.join(W.assets(), "modules", "own.json")
        mods = {m["module"]: m for m in W.load_catalog(path)}
        for name in ("MMM-FlingPortKeys", "MMM-FlingPortClimate",
                     "MMM-FlingPortAbout", "MMM-FlingPortFavorites"):
            self.assertEqual(mods[name].get("kind"), "module", name)

    def test_bundled_catalog_v2_loads(self):
        path = os.path.join(W.assets(), "modules", "catalog.json")
        mods = W.load_catalog(path)
        self.assertGreaterEqual(len(mods), 1)
        by = {m["module"]: m for m in mods}
        self.assertEqual(by["MMM-WiFiPassword"].get("kind"), "module")
        self.assertNotIn("weather", by)                      # not offered since 0.13.6: only what works with devices

    def test_bundled_start_surfaces_kind_offline_for_miniapp(self):
        path = os.path.join(W.assets(), "modules", "MMM-FlingPortNow")
        start = W.bundled_start(path, "en")
        self.assertEqual(start.get("kind"), "miniapp")
        self.assertIs(start.get("offline"), True)
        self.assertEqual(start.get("hosts"), [])
        self.assertIn("config", start)

    def test_install_does_not_require_kind(self):
        """kind/offline are catalog UI metadata; install still works without them."""
        root = tempfile.mkdtemp(prefix="fling-cat-")
        lib = W.Library(root)
        folder = os.path.join(W.assets(), "modules", "MMM-FlingPortNow")
        pkg = W.Package(W.read_package(folder))
        rec = lib.install(pkg, list(pkg.permissions), [], {"config": {}, "height": 0, "hosts": []})
        self.assertEqual(rec["module"], "MMM-FlingPortNow")
        self.assertNotIn("kind", rec)
        self.assertNotIn("offline", rec)

    @staticmethod
    def _start_from_entry(m, lang):
        """Mirror bundled_start's known-field pick without needing a bundled folder."""
        cfg = m.get("config") if isinstance(m.get("config"), dict) else {}
        picked = cfg.get(lang) if isinstance(cfg.get(lang), dict) else None
        if picked is None:
            picked = cfg.get("en") if isinstance(cfg.get("en"), dict) else {}
        out = {"config": picked, "height": m["height"] if type(m.get("height")) is int else 0,
               "hosts": list(m["hosts"]) if isinstance(m.get("hosts"), list) else [],
               "skip": list(m["hostsNotNeeded"]) if isinstance(m.get("hostsNotNeeded"), list) else []}
        if m.get("kind") in ("miniapp", "module"):
            out["kind"] = m["kind"]
        if type(m.get("offline")) is bool:
            out["offline"] = m["offline"]
        return out


if __name__ == "__main__":
    unittest.main()
