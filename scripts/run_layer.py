"""Run a trusted script with one isolated, version-checked P1 dependency layer."""
import argparse
from importlib.metadata import distributions
import os
from pathlib import Path
import subprocess

import mod
from run_r import child_env

LOCK = {
    "figkit": {"gseapy": "1.3.2"},
    "omicverse": {"pydeseq2": "0.7.0", "scverse-misc": "0.1.8"},
    "r": {"paletteer": "1.7.1", "rms": "8.3-0", "Hmisc": "5.3-2"},
}


def launch(cfg, root, backend, args):
    layer = (Path(root) / backend).resolve(strict=True)
    env = child_env()
    env["PYTHONNOUSERSITE"] = "1"
    env.pop("PYTHONPATH", None)
    if backend == "r":
        exe = cfg["rscript"]
        env["R_LIBS"] = os.pathsep.join([str(layer), cfg["r_lib"]])
        check = Path(__file__).with_name("check_layer.R")
        subprocess.run([exe, "--vanilla", str(check), str(layer),
                        *[f"{k}={v}" for k, v in LOCK[backend].items()]], env=env, check=True)
        prefix = [exe, "--vanilla"]
    else:
        exe = cfg[backend + "_python"]
        installed = {p.name.lower().replace("_", "-"): p.version
                     for p in distributions(path=[str(layer)])}
        if installed != LOCK[backend]:
            raise ValueError(f"Unexpected package set in {layer}: {installed}")
        env["PYTHONPATH"] = str(layer)
        prefix = [exe, "-P", "-X", "utf8"]
        check = ("import sys,importlib,importlib.metadata as m,pathlib;"
                 "root=pathlib.Path(sys.argv[1]);"
                 "print([(k,m.version(k)) for k in sys.argv[2:]]);"
                 "sys.exit(int(not all(pathlib.Path(importlib.import_module(k.replace('-', '_')).__file__)"
                 ".resolve().is_relative_to(root) for k in sys.argv[2:])))")
        subprocess.run([*prefix, "-c", check, str(layer), *LOCK[backend]], env=env, check=True)
    if not args:
        return 0
    return subprocess.call([*prefix, *args], env=env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2] / "p1-libs")
    parser.add_argument("backend", choices=LOCK)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    raise SystemExit(launch(mod.load_config()[0], opts.root, opts.backend, opts.args))
