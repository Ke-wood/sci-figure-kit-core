"""Exercise actual Qt actions, worker, saved projects and exported artifacts."""
import csv
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
from uuid import uuid4
import zipfile

from PySide6.QtCore import QEventLoop,QTimer,Qt
from studio import QApplication,Studio,QMessageBox
from analyze import Analyze
from centers import MODS


def check(root,method,kind,source,out=None,view=None):
    with (MODS/source).open(encoding="utf-8-sig",newline="") as f:
        headers,*rows = list(csv.reader(f))
    if kind=="Column" and method not in ("rm","mixed"):
        headers = ["Baseline","Recovery"]
        rows = [r[1:] for r in rows]
    uid = str(uuid4())
    data = dict(objects=[dict(id=uid,kind="table",name="Measurements",layout=kind,
                              headers=headers,rows=rows)],draft="")
    host = Studio(root/(method+"-state-"+str(view)))
    host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    host.show()
    doc = host.active
    doc.populate(data)
    key = method+(view or "")
    def run(dlg):
        dlg.method.setCurrentIndex(dlg.method.findData(method))
        assert dlg.method.currentData()==method
        if view:
            dlg.view.setCurrentIndex(dlg.view.findData(view))
            dlg.theme.setCurrentIndex(dlg.theme.findData({"box":"mono","violin":"muted"}.get(view,"color")))
            assert dlg.view.currentData()==view
        dlg.unit.setText("independent sample")
        dlg.confirm.setChecked(True)
        assert dlg.make_graph.isChecked()
        if out:
            dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            dlg.show()
            QApplication.processEvents()
            dlg.grab().save(str(out/(key+"-setup.png")))
        dlg.accept()
        return dlg.result()
    with patch.object(Analyze,"exec",run),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        if method in ("tukey","pair_r"):
            doc.analyze()
        else:
            doc.graph()
    report = doc.results
    assert doc.running() and doc.pages[doc.current] is doc.plot
    wait = QEventLoop()
    report.refreshed.connect(wait.quit)
    QTimer.singleShot(90000,wait.quit)
    wait.exec()
    assert report.export.isEnabled() and doc.export_graph.isEnabled(), report.message.text()
    assert not doc.plot.external.isNull()
    archive = root/(key+".zip")
    with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(archive),"")):
        doc.export_graph.click()
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(len(z.read("out."+ext))>1000 for ext in ("pdf","svg","png"))
        for ext in ("pdf","svg","png"):
            path = root/(key+"."+ext)
            with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(path),"")):
                doc.save_figure.click()
            assert path.read_bytes()==z.read("out."+ext)
        audit = json.loads(z.read("analysis.json"))
        if out:
            (out/(key+".png")).write_bytes(z.read("out.png"))
        if method in ("games","tukey"):
            assert audit["template_result"]["view"]==(view or "points")
            expected = 18.7933528765823 if method=="games" else 20.9346378018318
            assert abs(audit["template_result"]["F"]-expected)<1e-10
            assert len(report.tables["Post hoc"])==4
        if method in ("rm","mixed","two_post","three"):
            results = audit["template_result"]
            assert audit["backend"]=="Python" and results["adjustment"]=="Holm"
            assert all(g["low"]<g["mean"]<g["high"] for g in results["groups"])
            assert all(p["p"]<=p["p_holm"]<=1 for p in results["pairs"])
            assert len(results["anova"])=={"rm":1,"mixed":1,"two_post":3,"three":7}[method]
            assert "p_holm" in report.tables["Comparisons"][0]
            if method=="mixed":
                assert results["missing"]==2 and "Wald test" in report.tables
                assert results["subjects"][0][1] is None
        if method.startswith("pair_"):
            assert abs(float(audit["template_result"]["mean_difference"])-1.75)<1e-10
            assert len(report.tables["Paired differences"])==9
    saved = root/(key+"-project")
    saved.mkdir()
    other = Studio(root/(key+"-second"))
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        other.new_path(saved,doc.data())
        assert other.active.pages[doc.analysis].tables==report.tables
        assert not other.active.pages[doc.current].external.isNull()
        if view:
            saved_dialog=Analyze(other.active,doc.analysis)
            assert saved_dialog.view.currentData()==view
            assert saved_dialog.theme.currentData()==audit["template_result"]["theme"]
    if view=="raincloud":
        current, count = doc.current,len(doc.book.items)
        with patch.object(Analyze,"exec",side_effect=AssertionError("Graph opened Analyze")):
            doc.graph()
        assert doc.current==current and len(doc.book.items)==count
        assert doc.graph_panel.isEnabled()
        assert not doc.running() and doc.save_figure.isEnabled(),report.message.text()
    doc.table.item(0,1).setText("999")
    assert not doc.export_graph.isEnabled() and doc.plot.external.isNull()
    doc.dirty=False
    host.close()
    other.close()
    print("OK",key,flush=True)


if __name__=="__main__":
    app=QApplication([])
    out = Path(sys.argv[1]) if len(sys.argv)>1 else None
    if out:
        out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for method in ("games","tukey"):
            check(root,method,"Long","sci-figure/examples/groups.csv",out)
        for method,kind in (("pair_py","Pairs"),("pair_r","Column")):
            check(root,method,kind,"sci-figure/examples/pairs.csv",out)
        check(root,"intervals","Intervals","network-tox/examples/intervals.csv",out)
        for view in ("box","violin","raincloud"):
            check(root,"games","Long","sci-figure/examples/groups.csv",out,view)
