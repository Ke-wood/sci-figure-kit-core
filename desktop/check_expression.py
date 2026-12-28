"""One shared count matrix, three real R models, saved graphs and layout."""
import csv
import json
from pathlib import Path
import runpy
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from check_templates import check,Studio,QApplication,Qt
from check_layout import wait
from layout_model import new_layout
from projects import write_project,read_project


def run(dest,tmp):
    headers,rows = runpy.run_path(str(Path(__file__).resolve().parents[2]/"mods/scripts/fixture_expression.py"))["sample"]()
    path = dest/"Counts.csv"
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        csv.writer(f).writerows([headers,*rows])
    objects = []
    page = dict(new_layout(),name="Volcano plots",kind="layout",id=str(uuid4()),
                width=196,height=300,uniform=dict(font_pt=8,stroke_pt=.8))
    for i,method in enumerate(("deseq2","limma","edger")):
        check(tmp,method,"Counts",path)
        archive = tmp/(method+".zip")
        with ZipFile(archive) as z:
            assert len(z.read("expression/Features.csv").splitlines())==601
            assert len(z.read("expression/Samples.csv").splitlines())==9
            audit = json.loads(z.read("analysis.json"))
            assert audit["backend"]=="R"
            engine = audit["template_result"]["summary"]["engine"]
        shutil.copyfile(archive,dest/archive.name)
        data,_ = read_project(tmp/(method+"-project"))
        table,report,graph = data["objects"]
        if not objects:
            table["name"] = "Synthetic counts"
            objects.append(table)
        report["source"] = report["snapshot"]["source"] = objects[0]["id"]
        report["name"] = engine+" results"
        graph["name"] = engine+" volcano"
        objects.extend([report,graph])
        page["panels"].append(dict(graph=graph["id"],x=4,y=4+98*i,w=188,h=96))
    objects.append(page)
    write_project(dest/"project",dict(objects=objects,draft="Synthetic counts only"),None)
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
            out = dest/("Expression."+ext)
            p.job.start(out)
            wait(p.job)
            assert out.is_file() and len(p.job.images)==3,p.job.message
        print(p.job.checks())
        assert not any("未识别到有效误差" in s for s in p.job.checks())
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        dest = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(tmp)/"demo"
        dest.mkdir()
        run(dest,Path(tmp))
