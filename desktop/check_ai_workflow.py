"""Exercise review, cancellation, a real ANOVA worker, SVG export and snapshot reuse."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
from time import monotonic
from unittest.mock import patch
from xml.etree import ElementTree

from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from linked import linked_sample
from projects import write_project,read_project
from test_workflow import example,analysis


def check(host,out):
    doc = host.active
    doc.populate(linked_sample())
    doc.tabs.setCurrentWidget(next(doc.pages[k] for k,o in doc.book.items.items() if o["kind"]=="table"))
    chat = doc.chat
    bridge = chat.bridge
    bridge.results.setChecked(True)
    bridge.cross.setChecked(True)
    bridge.toggle()
    before = doc.data()
    cmd = dict(example(),analysis=analysis())
    req = dict(action="review",revision=bridge.token(),command=cmd)
    assert bridge.request(req)["queued"]
    QTimer.singleShot(0,lambda:QApplication.activeModalWidget().reject())
    chat.apply_plan(chat.pending)
    assert doc.data()==before and "停止" in chat.status.text(),chat.status.text()
    print("PASS cancel",flush=True)
    csv = out/"sample.csv"
    csv.write_text("Group,Response\n"+"".join(",".join(row)+"\n" for row in doc.book.items[doc.current]["rows"]),encoding="utf8")
    req["command"] = dict(cmd,import_name="Imported",export=True)
    req["command"]["graphs"].append(dict(name="Alternative",view="dot",style=dict(theme="muted")))
    assert bridge.request(req)["queued"]
    path = out/"figure.svg"
    from PySide6.QtWidgets import QPushButton
    def confirm_export():
        dlg = QApplication.activeModalWidget()
        if dlg and monotonic()>deadline:
            dlg.reject()
            return
        if dlg and hasattr(dlg,"keep") and dlg.keep.isEnabled():
            dlg.cards[2][0].setChecked(False)
            dlg.grab().save(str(out/"gallery.png"))
            QTimer.singleShot(50,lambda:QApplication.activeModalWidget().accept())
            dlg.zoom(0)
            dlg.keep.click()
            return
        if dlg and "投稿前检查" in dlg.windowTitle():
            for button in dlg.findChildren(QPushButton):
                if button.text().startswith("选择导出") and button.isEnabled():
                    print("PASS proof dialog ready",flush=True)
                    button.click()
                    return
            if monotonic()>deadline:
                dlg.reject()
    deadline = monotonic()+100
    timer = QTimer()
    timer.timeout.connect(confirm_export)
    timer.start(200)
    with patch("layout_job.QFileDialog.getOpenFileName",return_value=(str(csv),"")), patch(
            "layout_job.QFileDialog.getSaveFileName",return_value=(str(path),"SVG (*.svg)")) as choose_output:
        QTimer.singleShot(0,lambda:QApplication.activeModalWidget().accept())
        chat.preview_change()
    timer.stop()
    choose_output.assert_called_once()
    assert doc.book.items[doc.current]["kind"]=="layout",chat.status.text()
    table,source,a,b,page = chat.journal.events[0]["targets"]
    assert not any(o["name"]=="Alternative" for o in doc.book.items.values())
    assert len(chat.flows[-1]["command"]["graphs"])==2
    assert doc.book.items[source]["source"]==table
    assert doc.pages[source].snapshot and doc.book.items[a]["source"]==doc.book.items[b]["source"]==source
    print("PASS analysis and creation",chat.status.text(),flush=True)
    job = doc.pages[page].job
    deadline = monotonic()+90
    while job.proc and monotonic()<deadline:
        QTest.qWait(30)
    assert path.exists() and ElementTree.parse(path).getroot().tag.endswith("svg"),job.message
    state = bridge.state()["context"]
    assert state["proof_ready"] and isinstance(state["checks"],list),state
    (out/"checks.json").write_text(json.dumps(state["checks"],ensure_ascii=False),encoding="utf8")
    print("PASS export and checks",state["checks"],flush=True)
    folder = out/"project"
    write_project(folder,doc.data(),None)
    snap = doc.pages[source].snapshot
    from flow_tools import undo
    from flow_visual import capture
    assert capture(doc).startswith("iVBOR")
    undo(chat)
    assert doc.data()==before and path.exists()
    print("PASS candidate selection, capture and workflow undo",flush=True)
    with patch("analyze.Report.start",side_effect=AssertionError):
        doc.populate(read_project(folder)[0])
        assert doc.pages[source].snapshot==snap
        doc.tabs.setCurrentWidget(doc.pages[a])
        chat.pending = __import__("actions").prepare(doc,dict(op="workflow",graphs=[dict(name="Reuse",view="bar")]))
        chat.apply_plan(chat.pending)
        assert doc.book.items[doc.current]["name"]=="Reuse",chat.status.text()
    print("PASS reopen and reuse",flush=True)


if __name__=="__main__":
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as tmp:
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.show()
        try:
            out = Path(sys.argv[1]) if len(sys.argv)>1 else Path(tmp)/"output"
            out.mkdir()
            check(host,out)
        finally:
            host.active.dirty = False
            host.close()
