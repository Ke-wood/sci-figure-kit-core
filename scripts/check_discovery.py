"""Offline checks for domain filtering and version boundaries."""
from pathlib import Path
import json
import sys
from unittest.mock import patch
from io import BytesIO
import mod

mod.MODS_DIR = str(Path(sys.argv[1]).resolve() / "mods")
cfg, _ = mod.load_config()
installed = {mid: {"phase": {"activated": True}} for mid in mod.list_mod_ids()}
with patch.object(mod, "load_state", return_value={"mods":installed}):
    full = mod.discover(cfg, include_all=True)
    assert len(full) == 11 and sum(map(len, full.values())) == 23
    simple = mod.discover(cfg)
    assert len(simple) == 9 and sum(map(len, simple.values())) == 19
    assert len(simple["palette"]) == 5 and simple["palette"][-1]["mode"] == "alternative"
    assert set(mod.discover(cfg, ["environment", "visual"])) == {"dose","growth","palette","figure"}
    installed["paletteer"]["enabled"] = False
    assert len(mod.discover(cfg)["palette"]) == 4
    assert len(mod.discover(cfg,include_all=True)["palette"]) == 5
with patch.object(mod, "_installed_r_version", return_value="3.23.1"), patch(
        "urllib.request.urlopen", return_value=BytesIO(b"Package: limma\nVersion: 3.68.5\n\nPackage: maftools\nVersion: 2.28.0\n")) as get:
    assert mod._remote_info(mod.load_mod("limma"), cfg)["latest"] == "3.68.5"
    assert mod._remote_info(mod.load_mod("maftools"), cfg)["latest"] == "2.28.0"
    assert "/3.23/" in get.call_args.args[0] and get.call_count == 1
    assert not mod._remote_info(mod.load_mod("clusterprofiler"), cfg)["latest"]
with patch.object(mod, "_installed_r_version", return_value=None):
    assert not mod._remote_info(mod.load_mod("limma"), cfg)["latest"]
print("23 extensions, 11 groups, 9 default groups, domain union, switches and Bioc series OK")

# Only an explicitly requested update may ask pip to upgrade.
pkg = mod.load_mod("shap")
plain = mod.build_commands(pkg,cfg,".")[0]["argv"]
up = mod.build_commands(pkg,cfg,".",upgrade=True)[0]["argv"]
assert "--upgrade" not in plain and "--upgrade" in up
with patch.object(mod,"_installed_py_version",return_value="0.54.1"):
    assert not mod.reached_target(cfg,pkg,{"kind":"pypi","latest":"0.55.0"})
    assert mod.reached_target(cfg,pkg,{"kind":"pypi","latest":"0.54.1"})
with patch.object(mod,"_installed_r_version",return_value="8.3-0"):
    assert mod.reached_target(cfg,{},{"kind":"cran","latest":"8.3.0"})
print("Upgrade flags and post-install verification OK")
