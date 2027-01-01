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
    for name,flags in [("A · Box",["points","box"]),("B · Bars",["points","bar"]),("C · Cloud",["density","half","points"])]:
        lib.save(name,dict(layers={"0":flags},native={"groups":{"0":{}}},symbols={}))
    before = deepcopy(doc.book.items[doc.current])
    panel.styles.shapes()
    dock = host.shape_dock
    d = dock.dialog
    assert d and d.docked and d.isVisible()
    wait(lambda:len(d.worker.cache)==3)
    worker = d.worker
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
