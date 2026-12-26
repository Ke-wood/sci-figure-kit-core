"""Normalize only the child environment of R launched by sci-figure-kit."""
import os
import platform
import sysconfig
import subprocess
import sys


def child_env(env=None, windows=None):
    env = dict(os.environ if env is None else env)
    if windows is None:
        windows = os.name == "nt"
    if windows:
        # cli 3.6.6 reads this in its Windows shutdown handler. Some hosts
        # filter it out, causing an access violation after successful plots.
        if not env.get("PROCESSOR_ARCHITECTURE"):
            arch = env.get("PROCESSOR_ARCHITEW6432") or platform.machine()
            if not arch:
                arch = {"win-amd64": "AMD64", "win-arm64": "ARM64",
                        "win32": "x86"}.get(sysconfig.get_platform())
            if arch:
                env["PROCESSOR_ARCHITECTURE"] = arch
        for key in ("LC_ALL", "LC_CTYPE", "LANG"):
            if env.get(key, "").lower() in ("c.utf-8", "c.utf8"):
                env.pop(key)
    return env


if __name__ == "__main__":
    import mod
    cfg, _ = mod.load_config()
    env = child_env()
    env["R_LIBS"] = cfg["r_lib"]
    sys.exit(subprocess.call([cfg["rscript"], *sys.argv[1:]], env=env))
