"""Exercise journal presets and error displays through the real workbench."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
import sys
from PySide6.QtCore import Qt,QEventLoop,QTimer
from PySide6.QtWidgets import QApplication,QMessageBox
from analyze import Analyze
from linked import linked_sample
from layout_model import new_layout
from check_styles import Studio,settle
from check_layout import wait
from projects import write_project


def run(dest,state):
    dest.mkdir()
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    doc = w.active
    data = linked_sample()
    src,dot,summary,bar,recovery,median,third = [o["id"] for o in data["objects"]]
    for obj in (data["objects"][0],data["objects"][4]):
        for row in obj["rows"]:
            row[0] = {"Control":"Control","Low":"Low concentration","High":"High concentration"}[row[0]]
    data["objects"][4]["rows"].reverse()
    doc.populate(data)
    doc.tabs.setCurrentWidget(doc.pages[src])

    def choose(d):
        d.method.setCurrentIndex(d.method.findData("welch"))
        d.annotation.setCurrentIndex(d.annotation.findData("brackets"))
        d.unit.setText("independent sample")
        d.make_graph.setChecked(True)
        d.confirm.setChecked(True)
        d.accept()
        return d.result()

    with patch.object(Analyze,"exec",choose),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        doc.graph()
    report = doc.results
    loop = QEventLoop()
    report.refreshed.connect(loop.quit)
    QTimer.singleShot(90000,loop.quit)
    if report.job:
        loop.exec()
    assert report.snapshot,report.message.text()
    frozen = report.snapshot.copy()
    graphs = [dot,bar,third,doc.current]
    with patch("analyze.Report.start",side_effect=AssertionError("refit")):
        for uid,preset,spread in zip(graphs,["nature","science","cell","nature"],["SD","SEM","95% CI","Bootstrap"]):
            doc.tabs.setCurrentWidget(doc.pages[uid])
            panel = doc.graph_panel
            fine = panel.fine
            fine.section.setCurrentIndex(fine.section.findData(7))
            controls = fine.press
            if uid==dot and "--unify" in sys.argv:
                from profile_gallery import Gallery
                def compare(d):
                    d.show()
                    while d.proc.state().value:
                        QApplication.processEvents()
                    QApplication.processEvents()
                    assert all(button.isEnabled() for _,button in d.cards.values()),d.message.text()
                    assert d.grab().save(str(dest/"Gallery.png"))
                    d.cards[preset][1].click()
                    return d.result()
                with patch.object(Gallery,"exec",compare):
                    controls.compare.click()
                assert controls.profile.currentData()==preset
            else:
                controls.profile.setCurrentIndex(controls.profile.findData(preset))
            if uid==bar:
                pub = fine.publication
                pub.live.setChecked(True)
                pub.size.setCurrentIndex(2)
                pub.fields["height_mm"].setValue(90)
                assert doc.book.items[uid]["appearance"]["fine"]["publication"]["height_mm"]==90
                pub.live.setChecked(False)
            controls.spread.setCurrentIndex(controls.spread.findData(spread))
            settle(doc)
            svg = (Path(doc.plot.rendered.name)/"out.svg").read_text("utf8")
            assert {"95% CI":"95% t CI","Bootstrap":"95% bootstrap CI"}.get(spread,spread) in svg
            assert doc.book.items[uid]["appearance"]["fine"]["press"]["profile"]==preset
            print(preset,spread,doc.plot.graph_message,flush=True)
        from zipfile import ZipFile
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(dest/"Welch.zip"),"")):
            doc.export_graph.click()
        with ZipFile(dest/"Welch.zip") as archive:
            assert archive.read("display_intervals.csv").count(b"Bootstrap,2000,42")==3
        panel.undo.click()
        panel.redo.click()
        settle(doc)
        assert report.snapshot==frozen
        page = dict(new_layout(),name="Publication",id=str(uuid4()),kind="layout",width=214,height=178)
        for i,g in enumerate(graphs):
            page["panels"].append(dict(graph=g,x=4+i%2*105,y=4+i//2*87,w=101,h=83))
        data = doc.data()
        data["objects"].append(page)
        if "--unify" in sys.argv:
            doc.populate(data)
            canvas = doc.pages[page["id"]]
            doc.tabs.setCurrentWidget(canvas)
            tools = doc.layout_tools
            tools.profile.setCurrentIndex(tools.profile.findData("nature"))
            tools.linked["legend"].setChecked(True)
            tools.linked["share_y"].setChecked(True)
            tools.live.setChecked(True)
            assert canvas.item["uniform"]==dict(profile="nature",lock=True,legend=True,share_y=True)
            canvas.travel(False)
            assert not canvas.item["uniform"]
            canvas.travel(True)
            wait(canvas.job)
            assert canvas.job.images and canvas.job.legend and not canvas.job.legend.isNull(),canvas.job.message
            data = doc.data()
            assert data["objects"][1]["appearance"]["fine"]["spread"]=="SD"
        write_project(dest/"project",data,None)
        doc.dirty = False
        w.close()
        w = Studio(state)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_path(dest/"project")
        doc = w.active
        layout = doc.pages[page["id"]]
        doc.tabs.setCurrentWidget(layout)
        w.show()
        QApplication.processEvents()
        for ext in ("png","pdf","svg"):
            out = dest/("Press."+ext)
            layout.job.start(out)
            wait(layout.job)
            assert out.exists(),layout.job.message
        print(layout.job.checks(),flush=True)
        doc.dirty = False
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]).resolve(),Path(tmp))
