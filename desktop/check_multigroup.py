"""Exercise reference and custom contrasts from an independently ordered SampleInfo."""
import csv
import runpy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from analyze import Analyze
from contrast_dialog import ContrastDialog
from check_layout import wait
from layout_model import new_layout
from projects import write_project
from studio import Studio


def run(dest,state,adjust=False):
    dest.mkdir()
    h,rows,metadata = runpy.run_path(str(Path(__file__).resolve().parents[2]/"mods/scripts/fixture_multigroup.py"))["sample"]()
    if not adjust:
        metadata = [r[:2] for r in metadata]
    tables = []
    for kind,values in (("Counts",[h,*rows]),("SampleInfo",metadata)):
        with (dest/(kind+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            csv.writer(f).writerows(values)
        tables.append(dict(id=str(uuid4()),kind="table",name=kind,layout=kind,headers=values[0],rows=values[1:]))
    counts,info = [t["id"] for t in tables]
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    doc = w.active
    doc.populate(dict(objects=tables,draft="Synthetic three-group counts only."))
    page = dict(new_layout(),name="Contrasts",kind="layout",id=str(uuid4()),
                width=210,height=300,uniform=dict(font_pt=8,stroke_pt=.8))
    for i,(method,weights) in enumerate([("deseq2",[-1,.5,.5]),("limma",[-1,0,1]),("edger",[0,-1,1])]):
        doc.tabs.setCurrentWidget(doc.pages[counts])
        def configure(d):
            assert d.sheet.currentData()==info and d.groups==["Control","Low","High"]
            d.fill(dict(zip(d.groups,weights)))
            if adjust:
                d.paired.setChecked(True)
                d.batch.setChecked(True)
                d.covariates.item(0).setCheckState(Qt.CheckState.Checked)
                assert d.spec()["adjust"]==["Subject","Batch","AgeScore"]
            d.accept()
            return d.result()
        def confirm(d):
            d.method.setCurrentIndex(d.method.findData(method))
            d.design_button.click()
            assert d.design["sheet"]==info
            d.unit.setText("subject" if adjust else "sample")
            d.confirm.setChecked(True)
            d.accept()
            return d.result()
        with patch.object(ContrastDialog,"exec",configure),patch.object(Analyze,"exec",confirm),patch.object(QMessageBox,"warning",side_effect=AssertionError):
            doc.graph()
        report = doc.results
        loop = QEventLoop()
        report.refreshed.connect(loop.quit)
        QTimer.singleShot(120000,loop.quit)
        if report.job:
            loop.exec()
        assert report.snapshot,report.message.text()
        assert [r[1] for r in report.tables["Contrast"][1:4]]==weights
        assert [r[0] for r in report.tables["Samples"][1:]]==h[1:]
        if adjust:
            assert dict(report.tables["Summary"][1:])["residual_df"]==8
            assert report.tables["SampleInfo"][0]==["Sample","Group","Subject","Batch","AgeScore"]
            assert len(report.tables["Encoding"])==4
        filename = dest/(method+".zip")
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(filename),"")):
            doc.export_graph.click()
        with ZipFile(filename) as z:
            assert len(z.read("expression/Model matrix.csv").splitlines())==19
        page["panels"].append(dict(graph=doc.current,x=4,y=4+98*i,w=202,h=96))
        print(method,dict(report.tables["Summary"][1:])["residual_df"],flush=True)
    data = doc.data()
    data["objects"].append(page)
    write_project(dest/"project",data,None)
    doc.dirty = False
    w.close()
    with patch("analyze.Report.start",side_effect=AssertionError("refit")):
        w = Studio(state)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_path(dest/"project")
        doc = w.active
        p = doc.pages[page["id"]]
        doc.tabs.setCurrentWidget(p)
        w.show()
        QApplication.processEvents()
        for ext in ("png","pdf","svg"):
            out = dest/("Contrasts."+ext)
            p.job.start(out)
            wait(p.job)
            assert out.is_file() and len(p.job.images)==3,p.job.message
        print(p.job.checks())
        if adjust:
            for uid in doc.book.models_for(info):
                assert doc.pages[uid].snapshot
                doc.tabs.setCurrentWidget(doc.pages[uid])
                dialog = Analyze(doc,uid)
                config = ContrastDialog(dialog)
                assert config.spec()==doc.book.items[uid]["plan"]["design"]
                config.deleteLater()
                dialog.deleteLater()
        doc.pages[info].item(0,4 if adjust else 1).setText("Changed")
        assert len(doc.book.models_for(info))==3
        assert all(not doc.pages[k].snapshot for k in doc.book.models_for(info))
        doc.dirty = False
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]).resolve(),Path(tmp),"--adjust" in sys.argv)
