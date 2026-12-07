"""Packs each example module into a zip that Flingport's "Add from file" takes.

    python widgets/pack.py OUT_FOLDER [MODULE ...]

The module's files go in unchanged, in one top folder, as in GitHub's "Download ZIP"; SOURCE.md and licence
texts the module does not carry itself (catalog.json, addedLicenses) lie next to them. The same input gives the same bytes.
"""
import json, pathlib, sys, zipfile

HERE = pathlib.Path(__file__).resolve().parent


def catalog():
    return json.loads((HERE / "examples" / "catalog.json").read_text(encoding="utf-8"))["modules"]


def pack(entry, out):
    name = entry["module"]
    items = [(f, HERE / "examples" / name / f) for f in [*entry["files"], *entry["addedLicenses"], "SOURCE.md"]]
    target = pathlib.Path(out) / (name + ".zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, path in sorted(items):
            info = zipfile.ZipInfo(name + "/" + rel, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, path.read_bytes())
    return target


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    out, only = pathlib.Path(sys.argv[1]), sys.argv[2:]
    out.mkdir(parents=True, exist_ok=True)
    for entry in catalog():
        if not only or entry["module"] in only:
            target = pack(entry, out)
            print("%-24s %7d bytes" % (target.name, target.stat().st_size))


if __name__ == "__main__":
    main()
