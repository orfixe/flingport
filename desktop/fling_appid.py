# SPDX-License-Identifier: MIT
"""Which app a tile is: one answer for the panel, the menus, the import and the cards.

A tile is {"name", "link", "pkg"}. Two tiles are one app when they open the same thing on this TV:
the same package, the same id in the TV's own list, or a link and a package known to belong together
(FlingPort's catalogue, or a tile that holds both). The title proves nothing: two apps may share one.
A link that opens something inside an app (a profile, a title) is a tile of its own, and is compared
whole. Nothing here guesses by a prefix, and nothing here reads or writes settings.

    ids = Ids(catalog, tiles)       # `tiles`: this TV's; what they confirm holds for this TV only
    ids.key(app)                    # equal keys: one app. None: a tile that opens nothing
    ids.find(tiles, app)            # its place among `tiles`, or None
    ids.unique(tiles)               # doubles merged into the first of them, the order kept
"""
from __future__ import annotations

# The usual apps' ids in the lists of Samsung, Roku and LG TVs (as fling_samsung and fling_nettv open them)
OWN_IDS = {
    "com.google.android.youtube.tv": ("111299001912", "837", "youtube.leanback.v4"),
    "com.netflix.ninja": ("3201907018807", "12", "netflix"),
    "com.amazon.amazonvideo.livingroom": ("3201910019365", "13", "amazon"),
    "com.disney.disneyplus": ("3201901017640", "291097", "com.disney.disneyplus-prod"),
    "com.spotify.tv.android": ("3201606009684", "22297", "spotify-beehive"),
    "com.plexapp.android": ("3201512006963", "13535", "cdp-30"),
    "com.tubitv": ("41468",),
}
# Fire TV has these under Amazon's own packages
SAME_PKG = {"com.amazon.firetv.youtube": "com.google.android.youtube.tv",
            "com.amazon.avod": "com.amazon.amazonvideo.livingroom"}
_BY_ID = {i: pkg for pkg, ids in OWN_IDS.items() for i in ids}
TIZEN = "tizen:"                    # fling_samsung.tizen_link: tizen:<appId>:<type>


def own_id(link: str) -> str | None:
    """The app's id in the TV's own list, when that is what the tile holds instead of a link."""
    if link.startswith(TIZEN):
        return link[len(TIZEN):].rpartition(":")[0] or None
    return link if link and "://" not in link else None


class Ids:
    def __init__(self, catalog=(), tiles=()):
        self.home = {c["link"]: c["pkg"] for c in catalog if c.get("link") and c.get("pkg")}   # opens the app itself
        claims: dict = {}
        for a in tiles:
            if isinstance(a, dict) and a.get("link") and a.get("pkg"):
                claims.setdefault(a["link"], set()).add(self._pkg(a["pkg"]))
        # a link two packages claim (a web page) says nothing about which app it is
        self.linked = {link: next(iter(p)) for link, p in claims.items() if len(p) == 1}

    @staticmethod
    def _pkg(pkg: str) -> str:
        return SAME_PKG.get(pkg, pkg)

    def key(self, app: dict):
        link, pkg = app.get("link") or "", self._pkg(app.get("pkg") or "")
        own = own_id(link)
        if own:
            known = _BY_ID.get(own)
            # the tile's package may have come with the id (merge): the id is what opens
            return ("pkg", known, "") if known else ("own", own, "")
        if link in self.home and pkg in ("", self.home[link]):
            return ("pkg", self.home[link], "")
        pkg = pkg or self.linked.get(link, "")
        if pkg:
            return ("pkg", pkg, link)
        return ("link", link, "") if link else None

    def same(self, a: dict, b: dict) -> bool:
        k = self.key(a)
        return k is not None and k == self.key(b)

    def is_home(self, app: dict) -> bool:
        """It opens the app itself, not something inside it."""
        k = self.key(app)
        return bool(k) and (k[0] == "own" or (k[0] == "pkg" and not k[2]))

    def find(self, tiles, app: dict) -> int | None:
        k = self.key(app)
        return next((i for i, t in enumerate(tiles) if k is not None and self.key(t) == k), None)

    def merge(self, old: dict, new: dict, made=lambda app: ()) -> dict:
        """One tile of two that are one app: the place and the look of `old`, with every way to start it
        that only `new` knew. `made(app)`: the names FlingPort gives it, so a name that isn't among them
        is the person's own and stays."""
        out = dict(old)
        for k, v in new.items():
            if v and not out.get(k):
                out[k] = v
        link = new.get("link") or ""
        if own_id(link) and not own_id(old.get("link") or ""):
            out["link"] = link                 # the TV's own id is exact; the usual link follows from the package
            if not out.get("pkg") and self.key(old)[0] == "pkg":
                out["pkg"] = self.key(old)[1]
        a, b = old.get("name"), new.get("name")
        if a and b and a != b:
            names = {*made(old), *made(new)}
            if a in names and b not in names:
                out["name"] = b
        return out

    def unique(self, tiles, made=lambda app: ()) -> list[dict]:
        out, at = [], {}
        for t in tiles:
            if not isinstance(t, dict):
                continue
            k = self.key(t)
            if k is not None and k in at:
                out[at[k]] = self.merge(out[at[k]], t, made)
            else:
                if k is not None:
                    at[k] = len(out)
                out.append(dict(t))
        return out
