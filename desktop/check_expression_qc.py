"""Exercise MA and diagnostics from a previous expression project without a refit."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from check_layout import wait
from check_styles import settle
from layout_model import new_layout
from projects import write_project
from qc_dialog import QCDialog
from studio import Studio


def run(source,dest,state):
    dest.mkdir()
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.open_path(source)
    w.show()
    doc = w.active
    upstream = next(k for k,v in doc.book.items.items() if v.get("plan",{}).get("method")=="deseq2")
    volcano = doc.book.children(upstream)[0]
    graphs = [volcano]

    def variant(view):
        with patch("analyze.Report.start",side_effect=AssertionError("refit")):
            doc.variant.click()
            combo = doc.graph_panel.view
            combo.setCurrentIndex(combo.findData(view))
            settle(doc)
            assert doc.book.items[doc.current]["appearance"]["view"]==view
            graphs.append(doc.current)

    doc.tabs.setCurrentWidget(doc.pages[volcano])
    variant("ma")
    doc.tabs.setCurrentWidget(doc.pages[upstream])
    def setup(dialog):
        dialog.top.setValue(20)
        for i in range(dialog.grid.rowCount()):
            dialog.grid.item(i,2).setText("B"+str(i%2+1))
        return 1
    with patch.object(QCDialog,"exec",setup),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        doc.qc_button.click()
    report = doc.results
    assert report is not doc.pages[upstream]
    loop = QEventLoop()
    report.refreshed.connect(loop.quit)
    QTimer.singleShot(90000,loop.quit)
    if report.job:
        loop.exec()
    assert report.snapshot and len(report.tables["Ordered Z"])==21,report.message.text()
    print(report.tables["Summary"],flush=True)
    path = dest/"QC.zip"
    with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(path),"")):
        doc.export_graph.click()
    with ZipFile(path) as z:
        assert "Pearson" in z.read("quality/Report.txt").decode("utf-8-sig")
        assert len(z.read("quality/Expression.csv").splitlines())==21
        assert len(z.read("quality/Column order.csv").splitlines())==9
    graphs.append(doc.current)
    for key in ("sample_corr","distribution","sample_pca"):
        variant(key)
    page = dict(new_layout(),name="Expression overview",kind="layout",id=str(uuid4()),
                width=276,height=344,uniform=dict(font_pt=7.5,stroke_pt=.8))
    for i,g in enumerate(graphs):
        y,h = [(4,90),(98,142),(244,96)][i//2]
        page["panels"].append(dict(graph=g,x=4+i%2*136,y=y,w=132,h=h))
    data = doc.data()
    data["objects"].append(page)
    data["draft"] = "Synthetic expression counts and batch labels for testing."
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
            out = dest/("QC."+ext)
            p.job.start(out)
            wait(p.job)
            assert out.is_file() and len(p.job.images)==6,p.job.message
        print(p.job.checks())
        assert not p.job.checks()
        table = doc.pages[doc.book.items[upstream]["source"]]
        table.item(0,1).setText("99999")
        assert all(not doc.pages[k].snapshot for k in doc.book.pathways_for(upstream))
        doc.dirty = False
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(tmp))
