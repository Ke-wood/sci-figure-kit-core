"""Exercise remapped keys, saved layout and canvas focus in a temporary profile."""
from tempfile import TemporaryDirectory
from pathlib import Path
import sys
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication,QTabWidget
from studio import Studio
from workspace_controls import Preferences,PRESETS


def exercise(host,folder):
    d = host.active
    before = d.data()
    ui = Preferences(host)
    ui.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    ui.names.setEditText("My figures")
    ui.fill(PRESETS["紧凑双栏"])
    ui.store.setChecked(True)
    ui.bottom.setChecked(True)
    ui.edits["focus"].setKeySequence(QKeySequence("F9"))
    ui.show()
    QTest.qWait(100)
    assert ui.grab().save(str(folder/"layout.png"))
    ui.findChild(QTabWidget).setCurrentIndex(1)
    QTest.qWait(100)
    assert ui.grab().save(str(folder/"keys.png"))
    ui.accept()
    assert ui.result(),ui.note.text()
    host.activateWindow()
    d.plot.setFocus()
    QTest.qWait(150)
    QTest.keyClick(d.plot,Qt.Key.Key_F11)
    assert not host.focus_action.isChecked()
    QTest.keyClick(d.plot,Qt.Key.Key_F9)
    assert host.focus_action.isChecked()
    QTest.keyClick(d.plot,Qt.Key.Key_F9)
    assert not host.focus_action.isChecked()
    p = d.plot
    p.grab()
    h = next(h for h in p.hits if h[:2]==("point","Low") and p.hit(p.box(h).center())==h)
    QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=p.box(h).center().toPoint())
    QTest.qWait(350)
    assert d.side.widget(0).buttons[4].isChecked()
    assert host.grab().save(str(folder/"context.png"))
    assert before==d.data()
    print("PASS F11 released, F9 toggle, compact dual rails, lower tabs, scoped Low properties and unchanged graph")


if __name__=="__main__":
    app = QApplication([])
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1340,810)
        w.show()
        try:
            exercise(w,out)
        finally:
            w.active.dirty = False
            w.close()
