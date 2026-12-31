"""Native pointer gestures, without invoking a statistical worker."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QPoint,Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QColor
from check_styles import Studio,QApplication,read_project,settle

LEFT = Qt.MouseButton.LeftButton


def gesture(plot,kind,key,delta=None,cancel=False):
    item = next(h for h in plot.hits if h[:2]==[kind,key] or tuple(h[:2])==(kind,key))
    pos = plot.box(item).center().toPoint()
    assert plot.hit(pos)[:2]==item[:2],(item,plot.hit(pos))
    if delta is None:
        QTest.mouseDClick(plot,LEFT,pos=pos)
    else:
        QTest.mousePress(plot,LEFT,pos=pos)
        QTest.mouseMove(plot,pos+delta)
        if cancel:
            QTest.keyClick(plot,Qt.Key.Key_Escape)
        # This assertion measures the raw pointer delta, independent of nearby snap targets.
        QTest.mouseRelease(plot,LEFT,Qt.KeyboardModifier.AltModifier,pos=pos+delta)


def run(w,data,capture):
    doc = w.active
    doc.populate(data)
    doc.tabs.setCurrentWidget(doc.pages[data["objects"][2]["id"]])
    w.show()
    QApplication.processEvents()
    settle(doc)
    snapshot = doc.results.snapshot.copy()
    panel = doc.graph_panel
    fine = panel.fine
    plot = doc.plot
    w.resize(1360,870)
    QApplication.processEvents()
    doc.side.setCurrentIndex(1)
    gesture(plot,"axis","x2")
    assert doc.side.currentIndex()==0 and fine.axis.currentData()=="x2"
    gesture(plot,"error","")
    assert fine.section.currentData()==2
    gesture(plot,"title","title")
    assert panel.title.hasSelectedText()
    gesture(plot,"title","title",QPoint(30,14),True)
    assert not fine.data.get("moves")
    low = next(h for h in plot.hits if h[:2]==["point","Low"])
    original_files = {ext:Path(plot.rendered.name,"out."+ext).read_bytes() for ext in ("pdf","svg","png")}
    plot.viewport_state.scale(1.6,plot.box(low).center())
    gesture(plot,"point","Low")
    assert all(Path(plot.rendered.name,"out."+ext).read_bytes()==raw for ext,raw in original_files.items())
    plot.viewport_state.fit()
    symbols = fine.symbols
    assert fine.section.currentData()==4 and symbols.scope.currentData()=="Low"
    symbols.shape.setCurrentIndex(symbols.shape.findData("diamond"))
    for key,c in (("fill","#e99b4a"),("edge","#85412c")):
        with patch("canvas_controls.QColorDialog.getColor",return_value=QColor(c)):
            symbols.colors[key].click()
    symbols.spins["alpha"].setValue(75)
    symbols.spins["width"].setValue(8)
    settle(doc)
    if capture:
        QApplication.processEvents()
        w.grab().save(capture)
    svg = Path(plot.rendered.name,"out.svg").read_bytes()
    assert b"#e99b4a" in svg and b"#85412c" in svg
    for kind,key in (("title","title"),("sig",next(h[1] for h in plot.hits if h[1].startswith("sig-pair-"))),("text","0:y")):
        hits = lambda: next(plot.box(h).center() for h in plot.hits if h[1]==key)
        before = hits()
        delta = QPoint(20,12)
        gesture(plot,kind,key,delta)
        settle(doc)
        diff = hits()-before
        assert abs(diff.x()-20)<3 and abs(diff.y()-12)<3,(kind,diff)
    panel.undo.click()
    assert "0:y" not in fine.data["moves"]
    panel.redo.click()
    settle(doc)
    assert "0:y" in fine.data["moves"]
    assert snapshot==doc.results.snapshot
    assert json.loads(Path(plot.rendered.name,"appearance.json").read_text("utf8"))["fine"]==fine.data
    saved = doc.data()
    key = doc.current
    doc.populate(saved)
    doc.tabs.setCurrentWidget(doc.pages[key])
    settle(doc)
    assert fine.data["symbols"]["Low"]["alpha"]==75 and len(fine.data["moves"])==3
    doc.tabs.setCurrentWidget(doc.pages[data["objects"][3]["id"]])
    original = doc.plot.external.toImage()
    panel.ensure_map(doc.plot)
    from time import monotonic
    start = monotonic()
    while panel.job or panel.waiting:
        QApplication.processEvents()
        assert monotonic()-start<60
    gesture(doc.plot,"point","Control")
    assert doc.plot.external.toImage()==original and "appearance" not in doc.book.items[doc.current]
    pos = doc.plot.box(next(h for h in doc.plot.hits if h[1]=="0:y")).center().toPoint()
    doc.plot.clear_map()
    QTest.mousePress(doc.plot,LEFT,pos=pos)
    QTest.mouseRelease(doc.plot,LEFT,pos=pos+QPoint(14,11))
    settle(doc)
    assert "0:y" in fine.data["moves"]
    panel.undo.click()
    assert doc.plot.external.toImage()==original and "appearance" not in doc.book.items[doc.current]
    print("OK: original and styled graphs, mouse gestures, cancel, undo, redo, reopen, export")


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.resize(1580,1000)
        try:
            run(host,read_project(Path(sys.argv[1]))[0],sys.argv[2] if len(sys.argv)>2 else None)
        finally:
            host.active.dirty = False
            host.close()
