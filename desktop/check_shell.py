"""Exercise the desktop shell without touching a user's workspace or settings."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from studio import Studio,QApplication


def inspect(host,out):
    out.mkdir()
    doc = host.active
    def capture(label,w,h):
        host.resize(w,h)
        QTest.qWait(220)
        print(label,host.width(),host.height(),host.split.sizes(),flush=True)
        assert host.width()<=w and host.height()<=h
        assert host.grab().scaledToWidth(w,Qt.TransformationMode.SmoothTransformation).save(str(out/(label+".png")))
    host.workspace.setCurrentItem(host.workspace.topLevelItem(2).child(0))
    doc = host.active
    def pick(kind):
        doc.tabs.setCurrentWidget(next(doc.pages[k] for k,o in doc.book.items.items() if o["kind"]==kind))
    pick("table")
    capture("table",1280,760)
    pick("graph")
    capture("graph",1440,860)
    p = doc.plot
    hit = next(h for h in p.hits if h[0]=="point" and h[1]=="Low")
    QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=p.box(hit).center().toPoint())
    assert p.palette_bar.isVisible()
    capture("selection",1440,860)
    QTest.keyClick(p,Qt.Key.Key_Escape)
    doc.side.widget(0).buttons[4].click()
    capture("points",1440,860)
    host.show_ai()
    capture("ai",1100,700)
    assert doc.chat.log.height()>=120
    doc.chat.connection.click()
    capture("connection",1100,700)
    doc.chat.connection.click()
    doc.side.setCurrentIndex(0)
    capture("compact",1040,680)
    QApplication.setActiveWindow(host)
    QTest.keyClick(host,Qt.Key.Key_F11)
    capture("focus",1100,700)
    assert host.split.sizes()[2]==host.split.width()
    QTest.keyClick(host,Qt.Key.Key_F11)
    assert all(a.isChecked() for a in host.visibility)
    from workbench import Commands
    def choose():
        dlg = QApplication.activeModalWidget()
        if isinstance(dlg,Commands):
            dlg.search.setText("图")
            dlg.grab().save(str(out/"commands.png"))
            dlg.search.setText("bar plot")
            QTest.keyClick(dlg.search,Qt.Key.Key_Return)
    def abort():
        dlg = QApplication.activeModalWidget()
        if isinstance(dlg,Commands):
            dlg.reject()
    QTimer.singleShot(150,choose)
    QTimer.singleShot(3000,abort)
    QTest.keyClick(host,Qt.Key.Key_K,Qt.KeyboardModifier.ControlModifier)
    assert doc.book.items[doc.current]["name"]=="Bar plot"
    assert (out/"commands.png").is_file()
    QApplication.setActiveWindow(host)
    key = doc.current
    QTest.keyClick(host,Qt.Key.Key_W,Qt.KeyboardModifier.ControlModifier)
    assert doc.current!=key
    QTest.keyClick(host,Qt.Key.Key_T,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
    assert doc.current==key and not doc.dirty
    print("PASS F11 / Ctrl+K / Ctrl+W / Ctrl+Shift+T",flush=True)
    check_columns(host,out)


def check_columns(host,out):
    from unittest.mock import patch
    from PySide6.QtWidgets import QMessageBox,QMenu
    from column_manager import Columns
    from relations import populate
    doc = host.active
    table = doc.book.sheet("Treatment","Column")
    analysis = doc.book.create("analysis","Treatment mean",table)
    graph = doc.book.create("graph","Treatment graph",analysis)
    doc.populate(doc.book.export(""))
    doc.structure.emit()
    grid = doc.pages[table]
    doc.tabs.setCurrentWidget(grid)
    grid.paste_text("Vehicle\tLow\tHigh\n10\t15\t21\n12\t18\t24\n11\t16\t20\n9\t\t22",True)
    original = grid.state
    dialog = Columns(grid)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    dialog.list.setCurrentCell(1,0)
    dialog.tools[1].click()
    assert dialog.grab().save(str(out/"columns.png"))
    with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes) as ask:
        dialog.apply()
        ask.assert_called_once()
    assert doc.book.items[table]["rows"][0]==["10","21","15"]
    assert doc.book.result(analysis)[0][1][2]==21.75
    grid.step()
    assert grid.state==original and doc.book.result(analysis)[0][1][2]==49/3
    doc.tabs.dismiss(doc.tabs.indexOf(doc.pages[graph]))
    menu = QMenu()
    populate(menu,host,1)
    menu.actions()[-1].trigger()
    assert doc.current==graph and doc.tabs.isTabVisible(doc.tabs.currentIndex())
    print("PASS Column reorder, linked results, undo and downstream navigation",flush=True)


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.show()
        try:
            inspect(host,Path(sys.argv[1]))
        finally:
            for doc in host.projects.values():
                doc.dirty = False
            host.close()
