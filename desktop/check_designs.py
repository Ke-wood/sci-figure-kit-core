"""Synthetic designs through native Analyze → Graph → archive → reopen → redraw."""
import csv
from pathlib import Path
from random import Random
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from check_templates import check,Studio
from layout_model import new_layout
from projects import read_project,write_project
from check_layout import wait
from uuid import uuid4


def inputs():
    rng = Random(72)
    rows = []
    for i in range(24):
        baseline = rng.gauss(10,2)
        rows.append([round(baseline+shift+rng.gauss(0,1),3) for shift in (0,1,2.4,1.6)])
    yield "rm","Column",["Baseline","Day 1","Day 3","Day 7"],rows
    rows[0][1] = rows[4][3] = ""
    yield "mixed","Column",["Baseline","Day 1","Day 3","Day 7"],rows
    cells,wide = [],[]
    for site in ("Site 1","Site 2"):
        for i,dose in enumerate(("Low","Mid","High")):
            for _ in range(6):
                values = []
                for j,group in enumerate(("Control","Treatment")):
                    v = round(9+i+j*1.5+i*j*(1 if site=="Site 1" else -.7)+rng.gauss(0,.9),3)
                    cells.append([dose,group,site,v])
                    values.append(v)
                if site=="Site 1":
                    wide.append([dose,*values])
    yield "two_post","Grouped",["Dose","Control","Treatment"],wide
    yield "three","ThreeWay",["Dose","Group","Site","Response"],cells


def run(root):
    objects = []
    for method,kind,headers,rows in inputs():
        src = root/(method+".csv")
        with src.open("w",newline="",encoding="utf8") as f:
            w = csv.writer(f)
            w.writerow(headers)
            w.writerows(rows)
        check(root,method,kind,src)
        data,_ = read_project(root/(method+"-project"))
        for obj in data["objects"]:
            obj["name"] = method+" · "+obj["kind"]
            objects.append(obj)
    layout = dict(new_layout(),kind="layout",name="Figure 1 · Designs",id=str(uuid4()),
                  width=240,height=180,uniform=dict(font_pt=8,stroke_pt=.8))
    for i,obj in enumerate(o for o in objects if o["kind"]=="graph"):
        layout["panels"].append(dict(graph=obj["id"],x=4+i%2*118,y=4+i//2*88,w=114,h=84))
    objects.append(layout)
    dest = root/"project"
    write_project(dest,dict(objects=objects,draft="Synthetic data · 95% pointwise CI · Holm comparisons"),None)
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        w = Studio(root/"verify")
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_path(dest)
        page = w.active.pages[layout["id"]]
        w.active.tabs.setCurrentWidget(page)
        w.show()
        QApplication.processEvents()
        for ext in ("png","svg","pdf"):
            path = root/("designs."+ext)
            page.job.start(path)
            wait(page.job)
            assert path.stat().st_size>10000
        assert len(page.job.images)==4 and (root/"designs.png").exists()
        assert not any("未识别到有效误差" in issue or "图内说明" in issue for issue in page.job.checks())
        assert w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        root = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(tmp)
        if len(sys.argv)>1:
            root.mkdir()
        run(root)
