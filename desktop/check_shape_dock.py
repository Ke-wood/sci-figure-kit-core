"""Synthetic project, isolated library, real rendering, simulated drag events."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from unittest.mock import Mock,patch
from PySide6.QtCore import QEvent,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from studio import Studio
from shape_library import Shapes
from shape_drop import regions
from check_native_layers import wait
from check_styles import settle


def run(host,out):
    doc = host.active
    panel = doc.graph_panel
    lib = Shapes(doc.styles.library.directory)
    table = doc.book.lineage(doc.current)[0]
    rows = [[name,str(base+v)] for name,base in (("Control",9),("Low",14),("High",18))
            for v in (0,1,1.8,2.1,3.5,4.1,4.5,6.6)]
    doc.book.change(table,rows=rows)
    doc.update_branch(table)
    for name,flags in [("Box + dots",["points","box"]),("Column + dots",["points","bar"]),
                       ("Half violin",["density","half","points"]),("Violin + box",["density","box","points"])]:
        lib.save(name,dict(layers={"0":flags},native={"groups":{"0":{}}},symbols={}))
    before = deepcopy(doc.book.items[doc.current])
    panel.styles.shapes()
    dock = host.shape_dock
    d = dock.dialog
    assert d and d.docked and d.isVisible()
    wait(lambda:len(d.worker.cache)==4)
    worker = d.worker
    for i in range(4):
        d.tiles.setCurrentRow(i)
        d.pin.click()
    assert len(d.pins)==4 and d.compare.isEnabled()
    from shape_compare import Compare
    def look(window):
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        window.show()
        QTest.qWait(150)
        window.scale()
        assert window.grab().save(str(out/"compare.png"))
        window.common.click()
        wait(lambda:window.common.isEnabled())
        assert window.shared.images and window.shared.ticks[0]<=0,window.caption.text()
        assert window.grab().save(str(out/"common.png"))
        view = window.panes[0][1]
        QTest.mouseDClick(view,Qt.MouseButton.LeftButton,pos=view.rect().center())
        QTest.qWait(100)
        assert window.zoom.value()==260 and all(a.horizontalScrollBar().value()>0 for a,_,_ in window.panes)
        assert window.grab().save(str(out/"detail.png"))
        window.common.click()
        window.zoom.setValue(245)
        QTest.qWait(100)
        bar = window.panes[0][0].horizontalScrollBar()
        bar.setValue(bar.maximum()//2)
        assert all(a.horizontalScrollBar().value()>0 for a,_,_ in window.panes)
        window.reject()
        return 0
    with patch.object(Compare,"exec",look):
        d.review()
    d.tiles.setCurrentRow(0)
    drop = worker.drop
    drop.hover(d.tiles.item(1))
    assert drop.ghost.isVisible() and doc.book.items[doc.current]==before
    drop.clear()
    def send(kind,name="Low"):
        event = Mock()
        event.source.return_value = d.tiles
        event.type.return_value = kind
        event.position.return_value = regions(doc.plot,d.names)[name].center()
        worker.eventFilter(doc.plot,event)
        return event
    send(QEvent.Type.DragEnter)
    send(QEvent.Type.DragMove,"Control")
    send(QEvent.Type.DragMove)
    wait(lambda:drop.key in worker.cache)
    assert drop.ghost.isVisible() and drop.key[1]==(("Low","0"),)
    assert host.grab().save(str(out/"hover.png"))
    send(QEvent.Type.DragLeave)
    assert not drop.ghost.isVisible() and doc.book.items[doc.current]==before
    with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.No):
        send(QEvent.Type.Drop)
        wait(lambda:drop.key is None)
    assert doc.book.items[doc.current]==before
    with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
        send(QEvent.Type.Drop)
        wait(lambda:drop.key is None)
    settle(doc)
    assert panel.fine.data["layers"]=={"Low":["points","box"]},panel.fine.data
    assert d.isVisible()
    assert set(regions(doc.plot,d.names))==set(d.names),doc.plot.drop_slots
    doc.plot.viewport_state.zoom = 1.18
    send(QEvent.Type.DragMove,"High")
    wait(lambda:drop.key in worker.cache)
    assert drop.key[1]==(("High","0"),)
    send(QEvent.Type.DragLeave)
    panel.travel("undo")
    assert doc.book.items[doc.current]==before
    old = doc.current
    table = doc.book.lineage(old)[0]
    doc.tabs.setCurrentWidget(doc.pages[table])
    wait(lambda:dock.dialog is None)
    doc.tabs.setCurrentWidget(doc.pages[old])
    wait(lambda:dock.dialog is not None)
    wait(lambda:dock.dialog.apply.isEnabled())
    assert host.grab().save(str(out/"dock.png"))
    assert dock.dialog.worker.hits>0
    host.focus_action.setChecked(True)
    assert dock.isHidden()
    host.focus_action.setChecked(False)
    wait(lambda:dock.dialog and dock.dialog.apply.isEnabled())
    assert dock.dialog.worker.hits>0
    d = dock.dialog
    d.pin.click()
    d.tiles.setCurrentRow(1)
    wait(lambda:d.apply.isEnabled())
    d.pin.click()
    def choose(window):
        window.choose(list(d.pins.values())[1][1])
        return window.result()
    with patch.object(Compare,"exec",choose):
        d.review()
    settle(doc)
    assert all("bar" in flags for flags in panel.fine.data["layers"].values())
    panel.travel("undo")
    assert doc.book.items[old]==before
    rows = deepcopy(doc.book.items[table]["rows"])
    rows[0][1] = "31.5"
    doc.book.change(table,rows=rows)
    doc.update_branch(table)
    d.worker.refresh()
    assert not d.apply.isEnabled() and not d.pins
    count = d.worker.hits
    wait(lambda:d.apply.isEnabled())
    assert d.worker.hits==count
    print("PASS 4-way compare, linked zoom, adoption, hot cache, invalidation")
    print("PASS dock, hover, leave, cancel, single category, zoom, undo and rebind")


if __name__=="__main__":
    app = QApplication([])
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.resize(1570,885)
        host.show()
        try:
            run(host,out)
        finally:
            host.active.dirty = False
            host.close()
