"""Synthetic Welch graph and two linked panels. No user files or settings."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch
import sys
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from linked_status import recompute,QMessageBox
from page_axes import assign
from projects import write_project,read_project
from check_styles import settle


def wait(ready):
    end = monotonic()+120
    while not ready():
        QTest.qWait(40)
        assert monotonic()<end,"render timeout"


def run(host,out):
    d = host.active
    source = d.book.lineage(d.current)[0]
    plan = dict(method="welch",annotation="brackets",unit="sample",interval="SD")
    uid = d.book.analysis(source,"Welch",plan)
    d.make_page(uid)
    a = d.linked_graph(uid)
    d.tabs.setCurrentWidget(d.pages[a])
    d.update_branch(uid)
    d.structure.emit()
    report = d.pages[uid]
    with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
        recompute(d,uid)
    wait(lambda:report.job is None)
    assert report.snapshot,report.message.text()
    saved = report.snapshot["sha256"]
    fine = d.graph_panel.fine
    fine.preset("strong")
    fine.preset("open")
    settle(d)
    assert report.snapshot["sha256"]==saved
    assert any(h[0]=="sig" for h in d.plot.hits)
    fine.show_proof()
    proof = d.live_proof
    proof.gray.setChecked(True)
    def capture(label):
        QTest.qWait(420)
        proof.refresh()
        assert proof.image.source and proof.image.source.toImage().allGray()
        assert proof.gray.y()>=proof.image.geometry().bottom()
        assert host.grab().scaledToWidth(980,Qt.TransformationMode.SmoothTransformation).save(str(out/(label+".png")))
    capture("graph")
    b = d.linked_graph(uid,True)
    d.tabs.setCurrentWidget(d.pages[b])
    fine.preset("light")
    settle(d)
    with patch("pages.QInputDialog.getText",return_value=("Figure 1",True)):
        d.manage("layout")
    p = d.tabs.currentWidget()
    p.change(height=94,panels=[dict(graph=a,x=3,y=4,w=84,h=84),dict(graph=b,x=92,y=4,w=80,h=82)])
    p.selected = {0,1}
    d.layout_tools.match_size()
    p.change(uniform=assign(p.item,[a,b],"y",dict(min=0,max=40,step=10),"Response"))
    p.selected = {1}
    d.layout_tools.peers("y")
    assert p.selected=={0,1}
    d.layout_tools.selector.setCurrentIndex(3)
    wait(lambda:not p.job.proc and not p.job.delay.isActive())
    assert p.job.images,p.job.message
    assert p.job.axes[0]["limits"]["y"]==p.job.axes[1]["limits"]["y"]
    d.side.widget(0).reveal(d.sections["proof"])
    capture("layout")
    p.job.start(out/"figure.svg")
    wait(lambda:not p.job.proc)
    assert (out/"figure.svg").stat().st_size>1000,p.job.message
    assert report.snapshot["sha256"]==saved
    write_project(out/"project",d.data(),None)
    assert read_project(out/"project")[0]==d.data()
    print("PASS Welch snapshot, presets, grayscale, linked Y, SVG and project",flush=True)


if __name__=="__main__":
    app = QApplication([])
    dest = Path(sys.argv[1])
    dest.mkdir()
    with TemporaryDirectory() as tmp:
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.resize(1380,860)
        host.show()
        try:
            run(host,dest)
        finally:
            host.active.dirty = False
            host.close()
