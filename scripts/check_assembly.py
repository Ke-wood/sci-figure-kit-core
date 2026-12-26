"""Run with the path to the sibling mods checkout."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from assemble import assemble, CORE

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    out = root / "full"
    lock = assemble(sys.argv[1], out)
    for name, sha in lock["files"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == sha
    for target, ids in [(out, None), (root / "bad", ["sci-box"])]:
        try:
            assemble(sys.argv[1], target, ids)
        except ValueError:
            continue
        raise AssertionError(target)
    assemble(sys.argv[1], root / "minimal", ["drc"])
    assert not (root / "minimal/mods/shap").exists()
    assert (out / "mods/_template/templates/example.R").read_bytes() == (
        CORE / "mods/_template/templates/example.R").read_bytes()
    state = root / "envs/_mods/_state.json"
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"mods": {
        "mixture-tox": {"phase": {"activated": True}},
        "shap": {"enabled": True}}}), encoding="utf8")
    env = dict(os.environ, SCI_FIG_ROOT=str(root), SCI_FIG_ENVS="", PYTHONUTF8="1")

    def run(*args):
        return subprocess.check_output([sys.executable, str(out / "scripts/mod.py"),
                                        *args], env=env, encoding="utf8")

    before = state.read_bytes()
    run("doctor")
    assert state.read_bytes() == before
    assert len(json.loads(run("status", "--json"))["items"]) == len(lock["selected"]) + 2
    run("routes")
    routes = out / "references/routing-mods.md"
    assert "mixture-tox" in routes.read_text("utf8") and "mods/shap/" not in routes.read_text("utf8")
    run("disable", "mixture-tox")
    assert "mixture-tox" not in routes.read_text("utf8")
    run("enable", "mixture-tox")
    assert "mixture-tox" in routes.read_text("utf8")
    print("Assembly OK", lock["revisions"], len(lock["selected"]))
