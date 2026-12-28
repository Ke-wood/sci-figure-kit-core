"""Matrix integration in one actual project, with independent graph variants."""
import csv
import sys
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from uuid import uuid4
from unittest.mock import patch
from zipfile import ZipFile

from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from analyze import Analyze
from check_layout import wait
from check_styles import settle
from layout_model import new_layout
from projects import write_project
from studio import Studio


def sample(grouped=False):
    rng = Random(305)
    rows = []
    for i in range(24):
        a,b = rng.gauss(0,1),rng.gauss(0,1)
        if grouped:
            a += (i%3-1)*1.6
            b += 2*(i%3==1)
        values = [a,.86*a+.4*b,b,-.64*a+.45*b,.85*b-.17*a]
        rows.append([f"S{i+1:02}",*[str(round(10+v+rng.gauss(0,.34),3)) for v in values]])
    if grouped:
        for i,row in enumerate(rows):
            row.insert(1,("Control","Low","High")[i%3])
        return dict(id=str(uuid4()),kind="table",layout="GroupedMatrix",name="Synthetic groups",
                    headers=["Sample","Group","Mass","Height","Depth","Flow","Slope"],rows=rows)
    return dict(id=str(uuid4()),kind="table",layout="Matrix",name="Synthetic samples",
                headers=["Sample","Mass","Height","Depth","Flow","Slope"],rows=rows)


def run(dest,state,grouped=False):
    table = sample(grouped)
    with (dest/"samples.csv").open("w",newline="",encoding="utf-8-sig") as f:
        csv.writer(f).writerows([table["headers"],*table["rows"]])
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    doc = w.active
    doc.populate(dict(objects=[table],draft="Synthetic data · 24 independent observations"))
    graphs = []
    for method,titles in (("pearson",["Correlation","Pairs"]),("spearman",["Correlation","Pairs"]),
                          ("cluster",["Ordered Z","Branches","Column order","Row order"]),
                          ("pca",["Variance","Scores","Loadings"])):
        if grouped:
            if method not in ("cluster","pca"):
                continue
            if method=="pca":
                titles.append("Mean regions")
        doc.tabs.setCurrentWidget(doc.pages[table["id"]])
        def confirm(dlg):
            dlg.method.setCurrentIndex(dlg.method.findData(method))
            assert dlg.method.currentData()==method and dlg.make_graph.isChecked()
            dlg.unit.setText("sample")
            dlg.confirm.setChecked(True)
            dlg.accept()
            return dlg.result()
        with patch.object(Analyze,"exec",confirm),patch.object(QMessageBox,"warning",side_effect=AssertionError):
            doc.graph()
        report = doc.results
        loop = QEventLoop()
        report.refreshed.connect(loop.quit)
        QTimer.singleShot(90000,loop.quit)
        if report.job:
            loop.exec()
        assert report.snapshot and all(t in report.tables for t in titles),report.message.text()
        graphs.append(doc.current)
        filename = dest/(method+".zip")
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(filename),"")):
            doc.export_graph.click()
        with ZipFile(filename) as z:
            assert z.testzip() is None
            assert all(len(z.read("matrix/"+t+".csv"))>20 for t in titles)
        print(method,titles,flush=True)
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        saved = report.snapshot.copy()
        for view in (("biplot","score_points","loadings","scree") if grouped else ("loadings","scree")):
            doc.variant.click()
            combo = doc.graph_panel.view
            combo.setCurrentIndex(combo.findData(view))
            settle(doc)
            assert report.snapshot==saved
            assert doc.book.items[doc.current]["appearance"]["view"]==view
            assert doc.current not in graphs
            graphs.append(doc.current)
        layout = dict(new_layout(),kind="layout",name="Matrix overview",id=str(uuid4()),
                      width=260,height=350,uniform=dict(font_pt=7.5,stroke_pt=.8))
        for i,g in enumerate(graphs):
            y,h = [(4,96),(104,142),(250,96)][i//2]
            if grouped:
                y,h = [(4,132),(140,104),(248,98)][i//2]
            layout["panels"].append(dict(graph=g,x=4+i%2*128,y=y,w=124,h=h))
        data = doc.data()
        data["objects"].append(layout)
        write_project(dest/"project",data,None)
        doc.dirty=False
        w.close()
        w = Studio(state)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_path(dest/"project")
        doc = w.active
        page = doc.pages[layout["id"]]
        doc.tabs.setCurrentWidget(page)
        w.show()
        QApplication.processEvents()
        for ext in ("png","pdf","svg"):
            path = dest/("Matrix."+ext)
            page.job.start(path)
            wait(page.job)
            assert path.is_file() and len(page.job.images)==6,page.job.message
        print(page.job.checks(),flush=True)
        assert not any("未识别到有效误差" in msg or "配套展示" in msg for msg in page.job.checks())
        doc.tabs.setCurrentWidget(doc.pages[table["id"]])
        doc.table.item(0,1).setText("14")
        assert all(not doc.pages[o["id"]].snapshot for o in data["objects"] if o["kind"]=="analysis")
        doc.dirty=False
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        dest = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(tmp)/"demo"
        dest.mkdir()
        run(dest,Path(tmp)/"state","--grouped" in sys.argv)
