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
from PySide6.QtTest import QTest
from PySide6.QtGui import QColor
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
    fine = panel.fine
    fine.fields["min"].setText("20")
    fine.fields["max"].setText("10")
    fine.apply_axis()
    assert fine.message.text() and not fine.data
    for key,value in (("min","2"),("max","18"),("step","2")):
        fine.fields[key].setText(value)
    fine.apply_axis()
    assert not fine.message.text()
    fine.axis.setCurrentIndex(1)
    fine.fields["min"].setText("-1")
    fine.fields["max"].setText("5")
    fine.fields["step"].setText("1")
    fine.apply_axis()
    for i,color in enumerate(("#27728A","#BA542C","#6E5494")):
        fine.group.setCurrentIndex(i)
        with patch("fine_controls.QColorDialog.getColor",return_value=QColor(color)):
            fine.swatch.click()
    fine.line.setCurrentIndex(1)
    fine.spins["cap"][0].setValue(4)
    fine.spins["width"][0].setValue(125)
    fine.section.setCurrentIndex(fine.section.findData(3))
    fine.posthoc.click()
    fine.spins["rise"][0].setValue(3)
    assert panel.undo.isEnabled()
    QTest.keyClick(panel.title,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
    assert "rise" not in fine.data and panel.redo.isEnabled()
    QTest.keyClick(panel.title,Qt.Key.Key_Y,Qt.KeyboardModifier.ControlModifier)
    assert fine.data["rise"]==3
    saved_style = doc.book.items[second]["appearance"]
    panel.reset()
    assert "appearance" not in doc.book.items[second]
    panel.undo.click()
    assert doc.book.items[second]["appearance"]==saved_style
    settle(doc)
    assert doc.plot.external.toImage()!=before
    assert doc.pages[first].external.toImage()==before
    assert doc.results.snapshot==snapshot and doc.results.tables==tables
    assert not doc.running()
    archive = tmp/"variant.zip"
    with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(archive),"")):
        doc.export_graph.click()
    with zipfile.ZipFile(archive) as package:
        assert json.loads(package.read("appearance.json"))==saved_style
        svg = package.read("out.svg")
        assert b"adj. p" in svg and b"#ba542c" in svg and b"stroke-dasharray" in svg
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
    assert not panel.undo.isEnabled() and not panel.redo.isEnabled()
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
    assert copy.graph_panel.fine.data==saved_style["fine"]
    assert not copy.graph_panel.undo.isEnabled()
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
