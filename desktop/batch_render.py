"""Two renderings from prepared data. No statistics or project writes."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from graph_worker import render
from layout_render import build


def run(root):
    for name in ("before","after"):
        folder = root/name
        if (folder/"layout.json").exists():
            build(folder,"png")
        else:
            part = folder/"0"
            render(part,json.loads((part/"appearance.json").read_text("utf8")),preview=lambda:False)


if __name__=="__main__":
    run(Path.cwd())
