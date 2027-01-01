"""Exercise graph recipes on new observations with a different interval definition."""
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt
from check_styles import settle
from shape_ui import Templates
from linked_status import recompute,QMessageBox
from projects import write_project,read_project
from native_ui import publish
from native_bundles import manage,membership


def verify(d,out,origin,wait,verify_svg):
    d.tabs.setCurrentWidget(d.pages[origin])
    panel = d.graph_panel
    publish(panel,manage(panel.fine.data,"create","Cloud",["points:Control","density:Control"]))
    settle(d)
    dialog = Templates(panel)
    dialog.source.setCurrentText("Control")
    dialog.title.setText("Raincloud + box")
    dialog.run("save")
    assert dialog.list.count()==1,dialog.note.text()
    from PySide6.QtWidgets import QInputDialog,QFileDialog
    m = dialog.manager
    m.action("star")
    with patch.object(QInputDialog,"getText",return_value=("Distributions",True)):
        m.action("category")
    m.starred.setChecked(True)
    m.search.setText("missing")
    assert dialog.list.currentIndex()==-1 and not dialog.apply.isEnabled()
    m.search.setText("distrib rain")
    assert dialog.list.currentIndex()==0
    path = str(out/"shape.json")
    with patch.object(QFileDialog,"getSaveFileName",return_value=(path,"")):
        m.action("export")
    assert Path(path).exists(),dialog.note.text()
    with patch.object(QFileDialog,"getOpenFileName",return_value=(path,"")),patch.object(
            QInputDialog,"getText",return_value=("Round trip",True)):
        m.action("import")
    assert dialog.list.count()==2 and dialog.list.currentText()=="Round trip",dialog.note.text()
    assert m.meta["Round trip"]=={"category":"Distributions","favorite":True}
    with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
        dialog.run("remove")
    assert dialog.list.count()==1 and "Round trip" not in m.meta
    dialog.target.setCurrentText("Low")
    dialog.run("reuse")
    assert dialog.result(),dialog.note.text()
    settle(d)
    assert "points:Low" in membership(panel.fine.data)
    stored = deepcopy(d.book.items[origin])

    table = d.book.create("table","Second experiment")
    rows = [[g,str(m+v)] for g,m in zip(("Baseline","Drug A","Drug B"),(22,42,62))
            for v in (0,4,1,5,3,6,2,7)]
    d.book.change(table,rows=rows)
    d.make_page(table)
    plan = dict(method="welch",annotation="brackets",unit="sample",interval="SEM")
    uid = d.book.analysis(table,"Independent SEM",plan)
    d.make_page(uid)
    graph = d.linked_graph(uid)
    d.tabs.setCurrentWidget(d.pages[graph])
    d.update_branch(uid)
    d.structure.emit()
    report = d.pages[uid]
    with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
        recompute(d,uid)
    wait(lambda:report.job is None)
    assert report.snapshot,report.message.text()
    snapshot = report.snapshot["sha256"]
    before = deepcopy(d.book.items[graph])
    dialog = Templates(panel)
    assert dialog.list.count()==1,dialog.note.text()
    dialog.show()
    wait(lambda:dialog.apply.isEnabled() or "绘制" not in dialog.feedback.text())
    assert dialog.apply.isEnabled(),dialog.feedback.text()
    assert not dialog.tiles.item(0).icon().isNull()
    dialog.target.setCurrentIndex(dialog.target.count()-1)
    dialog.slots[1].setCurrentIndex(0)
    wait(lambda:dialog.apply.isEnabled())
    assert "Drug A" not in dict(dialog.key[1])
    assert d.book.items[graph]==before
    dialog.slots[1].setCurrentIndex(1)
    wait(lambda:dialog.apply.isEnabled())
    assert dialog.grab().save(str(out/"templates.png"))
    with patch("analyze.Report.start",side_effect=AssertionError("unwanted recompute")):
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.No):
            from PySide6.QtCore import QEvent
            from unittest.mock import Mock
            from PySide6.QtTest import QTest
            event = Mock()
            event.type.return_value = QEvent.Type.Drop
            event.source.return_value = dialog.tiles
            assert dialog.worker.eventFilter(dialog.image,event)
            event.accept.assert_called_once()
            QTest.qWait(25)
            assert d.book.items[graph]==before
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            assert dialog.worker.eventFilter(dialog.image,event)
            wait(lambda:dialog.result())
        assert dialog.result(),dialog.note.text()
        settle(d)
        assert len(membership(panel.fine.data))==6
        panel.travel("undo")
        assert d.book.items[graph]==before
        panel.travel("redo")
        settle(d)
    svg = (Path(d.plot.rendered.name)/"out.svg").read_bytes()
    assert b"SEM" in svg and b"Control" not in svg
    verify_svg(svg,Path(report.tmp.name),rows)
    assert d.book.items[origin]==stored
    assert d.book.items[table]["rows"]==rows
    assert report.snapshot["sha256"]==snapshot
    (out/"target-sem.svg").write_bytes(svg)
    write_project(out/"template-project",d.data(),None)
    assert read_project(out/"template-project")[0]==d.data()
    print("PASS recipe library, direct reuse, SD to SEM across new data, linked groups and history")
