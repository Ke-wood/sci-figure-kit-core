"""Native Graph integration check. Uses a previously saved estimation project."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch
import zipfile

from PySide6.QtCore import Qt,QEventLoop
from PySide6.QtWidgets import QApplication
from studio import Studio
from projects import read_project


def settle(doc):
    panel = doc.graph_panel
    start = monotonic()
    shown = False
    while panel.delay.isActive() or panel.job or panel.waiting:
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents,20)
        if not shown and panel.note.text().startswith("预览已更新"):
            print("Preview visible",round(monotonic()-start,3),flush=True)
            shown = True
        if monotonic()-start>65:
            raise AssertionError("Preview timed out")
    assert doc.save_figure.isEnabled(), panel.note.text()
    assert doc.plot.rendered
    return monotonic()-start


def check(host,tmp,capture=None):
    doc = host.active
    first = doc.current
    report = doc.results
    snapshot = report.snapshot.copy()
    tables = report.tables.copy()
    source = doc.analysis
    before = doc.plot.external.toImage()
    doc.variant.click()
    second = doc.current
    assert first!=second and doc.results is report and doc.analysis==source
    panel = doc.graph_panel
    panel.title.setText("Dose response")
    panel.view.setCurrentIndex(panel.view.findData("box"))
    panel.theme.setCurrentIndex(panel.theme.findData("mono"))
    assert not doc.save_figure.isEnabled()
    print("Cold draw",round(settle(doc),3),flush=True)
    panel.sizes["font"].setValue(105)
    panel.sizes["stroke"].setValue(120)
    panel.sizes["marker"].setValue(110)
    panel.grid.setChecked(False)
    panel.title.setText("Old title")
    panel.delay.stop()
    panel.draw()
    panel.title.setText("Final title")
    print("Warm draw with superseded request",round(settle(doc),3),flush=True)
    assert doc.plot.external.toImage()!=before
    assert doc.pages[first].external.toImage()==before
    assert doc.results.snapshot==snapshot and doc.results.tables==tables
    assert not doc.running()
    archive = tmp/"variant.zip"
    with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(archive),"")):
        doc.export_graph.click()
    with zipfile.ZipFile(archive) as package:
        assert json.loads(package.read("appearance.json"))["view"]=="box"
        assert b"Final title" in package.read("out.svg") and b"Old title" not in package.read("out.svg")
        for name in ("request.json","analysis.json","estimates.csv","comparisons.csv"):
            assert package.read(name)==(Path(report.tmp.name)/name).read_bytes()
        for ext in ("pdf","svg","png"):
            dest = tmp/("graph."+ext)
            with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(dest),"")):
                doc.save_figure.click()
            assert dest.read_bytes()==package.read("out."+ext)
    if capture:
        QApplication.processEvents()
        host.grab().scaledToWidth(1300,Qt.TransformationMode.SmoothTransformation).save(str(capture))
    doc.tabs.setCurrentWidget(doc.pages[first])
    assert not panel.title.text() and doc.save_figure.isEnabled()
    doc.tabs.setCurrentWidget(doc.pages[second])
    assert panel.title.text()=="Final title" and doc.save_figure.isEnabled()
    saved = tmp/"reopen"
    saved.mkdir()
    other = Studio(tmp)
    other.new_path(saved,doc.data())
    copy = other.active
    copy.tabs.setCurrentWidget(copy.pages[second])
    settle(copy)
    assert copy.results.snapshot==snapshot and copy.graph_panel.title.text()=="Final title"
    assert copy.pages[first].external.toImage()==before
    copy.graph_panel.reset()
    assert copy.plot.external.toImage()==before
    copy.dirty = False
    other.close()
    panel.title.setText("Invalidated")
    panel.delay.stop()
    panel.draw()
    doc.table.item(0,1).setText("999")
    assert doc.pages[first].external.isNull() and doc.pages[second].external.isNull()
    assert not doc.save_figure.isEnabled() and not doc.results.snapshot
    doc.dirty=False
    print("OK: two graphs, shared immutable analysis, latest preview, exports, reopen, reset and invalidation")


if __name__=="__main__":
    app=QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        w=Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1580,1000)
        data,_=read_project(Path(sys.argv[1]))
        w.active.populate(data)
        w.show()
        QApplication.processEvents()
        try:
            check(w,Path(tmp),Path(sys.argv[2]) if len(sys.argv)>2 else None)
        finally:
            w.active.dirty=False
            w.close()
