"""Run under figkit. Confirm redraw never modifies the source results."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from check_analysis import sample, WORKER
from graph_style import defaults
from graph_worker import render
from methods import METHODS, prepare_input


def generate(method):
    folder = base/method
    folder.mkdir()
    if method=="intervals":
        request = prepare_input(dict(layout="Intervals",rows=[["A","3","1","5","Range"]]),
            dict(method=method,unit="sample",interval="Source bounds",annotation="none"))
    else:
        request = sample(method)
    (folder/"request.json").write_text(json.dumps(request),"utf8")
    result = subprocess.run([sys.executable,"-I","-X","utf8",str(WORKER)],cwd=folder,
                            capture_output=True,timeout=210)
    assert not result.returncode,(method,result.stderr.decode("utf8","replace")[-500:])
    return method,folder,request


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp,ThreadPoolExecutor(3) as pool:
        base = Path(tmp)
        generated = list(pool.map(generate,sys.argv[1:] or list(METHODS)[1:]))
        for method,folder,request in generated:
            style = defaults(request["plan"])
            style.update(title="Saved estimates",theme="mono",marker=120,stroke=115,font=105,grid=False)
            style["fine"] = dict(width=150,cap=5,line="dashed",ink="#823456",opacity=30,
                                 colors={str(request["rows"][0][0]):"#123fab"},posthoc=True,
                                 offset=3,rise=4,spacing=2)
            if method!="factorial":
                style["fine"]["axes"] = {"x" if method=="intervals" else "y":{"min":-10,"max":100,"step":10}}
            if style["view"]=="dot":
                style["view"]="bar"
            if style["view"]=="points":
                style["view"]="raincloud"
            if method=="dose":
                style["fine"]["axes"]["x"] = {"min":.1,"max":100}
            if method in ("pair_py","pair_r"):
                style["fine"]["colors"] = {"A":"#123fab"}
            original = {p:p.read_bytes() for p in folder.iterdir() if p.is_file() and p.stem!="out"}
            with patch("studio_analysis.analyse",side_effect=AssertionError("unexpected analysis")), \
                 patch("subprocess.run",side_effect=AssertionError("unexpected subprocess")):
                render(folder,style)
            assert all(p.read_bytes()==v for p,v in original.items())
            svg = (folder/"out.svg").read_bytes()
            assert b"Saved estimates" in svg
            if method not in ("factorial","fit","dose"):
                assert b"#123fab" in svg,method
                assert b"#823456" in svg,method
            if method=="welch":
                assert b"sig-letter-" in svg
            if method=="paired":
                assert b"sig-bracket-" in svg and b"sig-label-" in svg
            print(method,"redraw OK",flush=True)
