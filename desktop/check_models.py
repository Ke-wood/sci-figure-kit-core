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


from model_fields import Fields
from options_dialog import Options
from methods import MODEL_SCRIPTS

CASES = {
    "validation":[("logistic",["Scores","AUC","Curves","Validation","Calibration","Youden"],["estimates","model_roc","calibration"])],
    "advanced":[("ols",["Encoding","VIF","Heteroscedasticity"],["residuals"]),
                ("logistic",["Encoding","VIF","Coefficients"],["estimates"]),
                ("cox",["Encoding","VIF","PH test"],[])],
    "survival":[("km",["Groups","At risk","Log-rank","Survival"],[]),("cox",["Hazard ratios"],[]),
                ("roc",["Curves","AUC","Youden","DeLong"],["auc"])],
    "regression":[("partial",["Correlation"],[]),("ols",["Diagnostics","Coefficients","Predictions"],["residuals","qq","influence","estimates"]),
                  ("logistic",["Diagnostics","Coefficients"],["estimates","residuals","influence"])],
}


def sample():
    from math import exp
    rng = Random(308)
    rows = []
    for i in range(120):
        x,z = rng.gauss(0,1),rng.gauss(0,1)
        y = 1.2*x-.7*z+rng.gauss(0,1)
        event = int(rng.random()<1/(1+exp(-x+.6*z)))
        survival_rng = Random(812+i)
        t = survival_rng.expovariate(.04*exp(.6*x-.4*z+.6*(i%2)))
        censor = min(30,survival_rng.expovariate(.015))
        values = (y,x,z,event,min(t,censor),int(t<=censor),i%2)
        rows.append([f"S{i+1:03}",*[str(round(v,5)) for v in values]])
    return dict(id=str(uuid4()),kind="table",layout="Matrix",name="Synthetic samples",
                headers=["Sample","Response","Dose","Age","Truth","Time","Event","Group"],rows=rows)


def run(dest,state,case):
    table = sample()
    if case in ("advanced","validation"):
        for i,r in enumerate(table["rows"]):
            r[-1] = ("North","East","West")[i%3]
    with (dest/"samples.csv").open("w",newline="",encoding="utf-8-sig") as f:
        csv.writer(f).writerows([table["headers"],*table["rows"]])
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    doc = w.active
    doc.populate(dict(objects=[table],draft="Synthetic data · 120 independent observations"))
    graphs = []
    for method,titles,variants in CASES[case]:
        variables = {"km":["Time","Event","Group"],"cox":["Time","Event","Dose","Age"],
                     "roc":["Truth","Dose","Age"],"logistic":["Truth","Dose","Age"]}.get(method,["Response","Dose","Age"])
        if case in ("advanced","validation"):
            variables.append("Group")
            if method=="ols":
                variables = ["Response","Group","Dose","Age"]
        def configure(o):
            assert o.refs["Group"].currentData()=="East"
            o.refs["Group"].setCurrentText("Reference · North")
            for i in range(o.interactions.count()):
                item = o.interactions.item(i)
                if set(item.data(Qt.ItemDataRole.UserRole))=={"Dose","Group"}:
                    item.setCheckState(Qt.CheckState.Checked)
            if case=="validation":
                o.folds.setCurrentIndex(o.folds.findData(5))
                o.reps.setValue(1000)
                o.seed.setValue(8)
            if method!="cox":
                o.robust.setChecked(True)
            return 1
        def choose(d):
            d.one.setCurrentText(variables[0])
            d.two.setCurrentText(variables[1])
            for i in range(d.extra.count()):
                item = d.extra.item(i)
                if item.text() in variables[2:]:
                    item.setCheckState(Qt.CheckState.Checked)
            d.accept()
            return d.result()
        doc.tabs.setCurrentWidget(doc.pages[table["id"]])
        def confirm(dlg):
            dlg.method.setCurrentIndex(dlg.method.findData(method))
            assert dlg.method.currentData()==method and dlg.make_graph.isChecked()
            dlg.fields.click()
            assert dlg.variables==variables
            if case in ("advanced","validation"):
                dlg.model_button.click()
            dlg.unit.setText("sample")
            dlg.confirm.setChecked(True)
            dlg.accept()
            return dlg.result()
        with patch.object(Options,"exec",configure),patch.object(Fields,"exec",choose),patch.object(Analyze,"exec",confirm),patch.object(QMessageBox,"warning",side_effect=AssertionError):
            doc.graph()
        report = doc.results
        loop = QEventLoop()
        report.refreshed.connect(loop.quit)
        QTimer.singleShot(90000,loop.quit)
        if report.job:
            loop.exec()
        assert report.snapshot and all(t in report.tables for t in titles),report.message.text()
        edit = Analyze(doc,doc.analysis)
        assert edit.variables==variables
        if case=="advanced":
            assert edit.model_options["references"]=={"Group":"North"}
            assert len(report.tables["VIF"])==7
        if case=="validation":
            assert edit.model_options["folds"]==5
            assert edit.model_options["reps"]==1000 and edit.model_options["seed"]==8
            assert {row[3] for row in report.tables["Scores"][1:]}==set(range(1,6))
            assert len(report.tables["Scores"])==121
            print(report.tables["Validation"],flush=True)
        edit.deleteLater()
        graphs.append(doc.current)
        filename = dest/(method+".zip")
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(filename),"")):
            doc.export_graph.click()
        with ZipFile(filename) as z:
            assert z.testzip() is None
            assert all(len(z.read(MODEL_SCRIPTS[method]+"/"+t+".csv"))>20 for t in titles)
        print(method,titles,flush=True)
        saved = report.snapshot.copy()
        with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
            for view in variants:
                doc.variant.click()
                combo = doc.graph_panel.view
                combo.setCurrentIndex(combo.findData(view))
                settle(doc)
                assert report.snapshot==saved
                assert doc.book.items[doc.current]["appearance"]["view"]==view
                if view in ("auc","model_roc","calibration") or (view in ("residuals","qq") and method=="ols") or (view=="estimates" and method=="logistic"):
                    graphs.append(doc.current)
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        layout = dict(new_layout(),kind="layout",name="Model overview",id=str(uuid4()),
                      width=290,height=110*((len(graphs)+1)//2)+4,uniform=dict(font_pt=8,stroke_pt=.8))
        for i,g in enumerate(graphs):
            layout["panels"].append(dict(graph=g,x=4+i%2*143,y=4+i//2*110,w=139,h=106))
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
            path = dest/("Models."+ext)
            page.job.start(path)
            wait(page.job)
            assert path.is_file() and len(page.job.images)==len(graphs),page.job.message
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
        run(dest,Path(tmp)/"state",sys.argv[2])
