"""Native Analyze, frozen Graph variants, Layout and export regression."""
from pathlib import Path
from random import Random
from math import erfc,sqrt
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
import csv
from zipfile import ZipFile

from check_templates import check,Studio,QApplication,Qt
from check_layout import wait
from graph_style import defaults
from layout_model import new_layout
from projects import write_project,read_project


def examples():
    rng = Random(812)
    points = []
    for i in range(180):
        x = rng.gauss(0,1.1)
        se = rng.uniform(.24,.65)
        points.append([f"F{i:03}",round(x,4),erfc(abs(x)/se/sqrt(2)),round(se,4)])
    yield "volcano","Volcano",["Feature","log2FC","p","SE"],points,"plain"
    yield "forest","Forest",["Study","Effect","SE"],[
        [f"Study {i+1}",round(rng.gauss(.28,.45),3),round(rng.uniform(.12,.39),3)]
        for i in range(8)],"fixed"
    yield "enrich","Enrichment",["Term","Hits","Selected","SetSize","Background"],[
        [f"Set {i+1:02}",hits,80,60+i*6,1200] for i,hits in enumerate((20,12,18,9,25,5,7,1,0))],"bars"


def run(dest,tmp):
    objects,graphs = [],[]
    for method,kind,headers,rows,variant in examples():
        path = dest/(kind+".csv")
        with path.open("w",encoding="utf-8-sig",newline="") as f:
            csv.writer(f).writerows([headers,*rows])
        check(tmp,method,kind,path)
        with ZipFile(tmp/(method+".zip")) as z:
            assert "evidence/Summary.csv" in z.namelist()
        data,_ = read_project(tmp/(method+"-project"))
        table,report,graph = data["objects"]
        for obj in data["objects"]:
            obj["name"] = kind+" · "+obj["kind"]
        objects.extend(data["objects"])
        graphs.append(graph)
        if method!="volcano":
            extra = dict(graph,id=str(uuid4()),name=kind+" · "+variant,
                         appearance=dict(defaults(report["plan"]),view=variant))
            objects.append(extra)
            graphs.append(extra)
    page = dict(new_layout(),name="Summary data",kind="layout",id=str(uuid4()),
                width=244,height=270,uniform=dict(font_pt=7.5,stroke_pt=.8))
    for graph,(x,y,w,h) in zip(graphs,[(4,4,236,82),(4,90,116,82),(124,90,116,82),
                                       (4,176,116,90),(124,176,116,90)]):
        page["panels"].append(dict(graph=graph["id"],x=x,y=y,w=w,h=h))
    objects.append(page)
    write_project(dest/"project",dict(objects=objects,draft="Synthetic data only"),None)
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        w = Studio(tmp/"studio")
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_path(dest/"project")
        doc = w.active
        p = doc.pages[page["id"]]
        doc.tabs.setCurrentWidget(p)
        w.show()
        QApplication.processEvents()
        for ext in ("png","pdf","svg"):
            out = dest/("Evidence."+ext)
            p.job.start(out)
            wait(p.job)
            assert out.is_file() and len(p.job.images)==5,p.job.message
        print(p.job.checks())
        assert not any("未识别到有效误差" in s for s in p.job.checks())
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        dest = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(tmp)/"demo"
        dest.mkdir()
        run(dest,Path(tmp))
