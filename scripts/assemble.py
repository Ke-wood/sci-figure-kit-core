"""Assemble two clean Git checkouts into a new, disposable runtime."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import mod

CORE = Path(__file__).resolve().parents[1]


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args])


def revision(path):
    if git(path, "status", "--porcelain"):
        raise ValueError(f"Commit local changes first: {path}")
    return git(path, "rev-parse", "HEAD").decode().strip()


def assemble(mods, target, selected=None):
    mods, target = Path(mods).resolve(), Path(target).resolve()
    if target.exists() or any(p in target.parents for p in (CORE, mods)):
        raise ValueError("Choose a new output directory outside both repositories")
    commits = {"core": revision(CORE), "mods": revision(mods)}
    catalog = json.loads((mods / "mods/_catalog.json").read_text("utf8"))
    entries = catalog["catalog"]
    ids = {p.parent.name for p in (mods / "mods").glob("*/mod.json")
           if not p.parent.name.startswith("_")}
    if (ids != {e["id"] for e in entries if e["status"] == "authored"}
            or len(entries) != len({e["id"] for e in entries})):
        raise ValueError("Catalog mismatch")
    chosen = ids if selected is None else set(selected)
    if not chosen <= ids:
        raise ValueError(f"Unknown or candidate: {chosen - ids}")
    for mid in ids:
        m = json.loads((mods / "mods" / mid / "mod.json").read_text("utf8"))
        if m["id"] != mid:
            raise ValueError(mid)
        mod.validate_mod(m)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        out = Path(temp) / "runtime"
        hashes = {}
        for repo in (CORE, mods):
            for raw in git(repo, "ls-files", "-z").split(b"\0"):
                if not raw:
                    continue
                name = raw.decode("utf8")
                parts = Path(name).parts
                if repo == mods:
                    if name != "mods/_catalog.json" and not (
                            len(parts) >= 3 and parts[0] == "mods" and parts[1] in chosen):
                        continue
                elif parts[0].startswith("."):
                    continue
                src, dest = repo / name, out / name
                if src.is_symlink() or not src.resolve().is_relative_to(repo):
                    raise ValueError(name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                data = src.read_bytes()
                with dest.open("xb") as f:
                    f.write(data)
                dest.chmod(src.stat().st_mode)
                hashes[name] = hashlib.sha256(data).hexdigest()
        lock = {"revisions": commits, "selected": sorted(chosen), "files": hashes}
        (out / "assembly.json").write_text(json.dumps(lock, indent=2), encoding="utf8")
        out.rename(target)
    return lock


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mods")
    ap.add_argument("target")
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    print(assemble(args.mods, args.target, args.only)["revisions"])
