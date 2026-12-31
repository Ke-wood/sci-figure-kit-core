"""Simulated clipboard text → saved plan → fresh graph. Disposable project only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch
import sys

from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
from studio import Studio
from grid import PastePreview
from linked_status import recompute,status
from replicates import Replicates


def check(host,out):
    doc = host.active
    table = doc.book.sheet("Dose","Column")
    doc.make_page(table)
    grid = doc.pages[table]
    doc.tabs.setCurrentWidget(grid)
    doc.structure.emit()
    assert doc.replicate_button.isVisible()
    text = ("Vehicle\t\t\tDrug\t\t\nR1\tR2\tR3\tR1\tR2\tR3\n10\t12\t11\t15\t18\t19")
    def preview():
        p = QApplication.activeModalWidget()
        if isinstance(p,PastePreview) and p.ok.isEnabled() and p.multi.isChecked():
            p.grab().save(str(out/"paste.png"))
            p.accept()
        elif p:
            p.reject()
    QTimer.singleShot(150,preview)
    with patch('grid.QApplication') as fake:
        fake.clipboard.return_value.text.return_value = text
        QTest.keyClick(grid,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
    assert grid.state[1]==[["10","15"],["12","18"],["11","19"]]
    uid = doc.book.analysis(table,"Welch",dict(method="welch",annotation="letters",unit="sample",interval="SD"))
    doc.make_page(uid)
    graph = doc.linked_graph(uid)
    doc.update_branch(uid)
    doc.structure.emit()
    assert uid in host.nodes and graph in host.nodes
    report = doc.pages[uid]
    def run(label):
        assert status(doc,uid)=="待更新"
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            recompute(doc,uid)
        end = monotonic()+100
        while report.job is not None and monotonic()<end:
            QTest.qWait(80)
        assert report.snapshot and status(doc,uid)=="已计算",report.message.text()
        image = doc.pages[graph].external
        assert not image.isNull() and image.save(str(out/(label+".png")))
        return report.tables["Comparisons"],image.toImage()
    old,pic = run("before")
    doc.inline_button.click()
    assert grid.surface() is grid.inline
    grid.inline.setCurrentCell(0,3)
    QTest.keyClick(grid.inline,Qt.Key.Key_F2)
    QTest.keyClicks(grid.inline.focusWidget(),"29")
    QTest.keyClick(grid.inline.focusWidget(),Qt.Key.Key_Return)
    QTest.qWait(150)
    assert grid.state[1][0][1]=="29",grid.state
    host.grab().save(str(out/"inline.png"))
    grid.step()
    doc.inline_button.click()
    assert grid.surface() is grid
    editor = Replicates(grid)
    editor.table.item(2,4).setText("29")
    editor.grab().save(str(out/"editor.png"))
    editor.apply()
    assert not report.snapshot and not report.export.isEnabled()
    assert doc.pages[graph].external.isNull()
    assert "待处理" in doc.linked_status.text()
    host.grab().save(str(out/"pending.png"))
    new,updated = run("after")
    assert old!=new and pic!=updated
    assert doc.book.items[graph]["source"]==uid
    grid.step()
    assert grid.state[1][0]==["10","15"] and not report.snapshot
    from clean_dialog import Cleanup
    doc.inline_button.click()
    t = grid.inline
    doc.linked_status.populate()
    policy = next(a.menu() for a in doc.linked_status.menu().actions()[0].menu().actions() if a.menu())
    policy.actions()[1].trigger()
    assert doc.automatic.rules[uid][0]==1
    t.write(0,3,[[" ２２,５ "]])
    t.setCurrentCell(0,3)
    dialog = Cleanup(grid)
    dialog.widths.setChecked(True)
    dialog.decimal.setChecked(True)
    dialog.grab().save(str(out/"cleanup.png"))
    dialog.apply()
    assert grid.state[1][0]==["10","22.5"]
    assert not report.snapshot and uid in doc.automatic.queue
    end = monotonic()+100
    while (doc.automatic.queue or report.job is not None) and monotonic()<end:
        QTest.qWait(80)
    assert report.snapshot and report.tables["Comparisons"]!=old,report.message.text()
    assert not doc.pages[graph].external.isNull()
    host.grab().save(str(out/"automatic.png"))
    print("PASS selected cleanup, delayed automatic Welch and graph",flush=True)
    print("PASS simulated clipboard, Welch recomputation, graph invalidation, undo",flush=True)


if __name__=="__main__":
    app = QApplication([])
    out = Path(sys.argv[1])
    out.mkdir()
    with TemporaryDirectory() as tmp:
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.show()
        try:
            check(host,out)
        finally:
            host.active.dirty = False
            host.close()
