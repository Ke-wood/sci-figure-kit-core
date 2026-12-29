"""Exercise batch fitting, linked joint plots and intersection extraction."""
import csv
import runpy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication,QMessageBox
from analyze import Analyze
from check_layout import wait
from layout_model import new_layout
from projects import write_project
from studio import Studio


def run(dest,state):
    dest.mkdir()
    h,rows,metadata = runpy.run_path(str(Path(__file__).resolve().parents[2]/"mods/scripts/fixture_multigroup.py"))["sample"]()
    metadata = [r[:2] for r in metadata]
    tables = []
    for kind,values in (("Counts",[h,*rows]),("SampleInfo",metadata)):
        with (dest/(kind+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            csv.writer(f).writerows(values)
        tables.append(dict(id=str(uuid4()),kind="table",name=kind,layout=kind,headers=values[0],rows=values[1:]))
    counts,info = [t["id"] for t in tables]
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    doc = w.active
    doc.populate(dict(objects=tables,draft="Synthetic three-group counts only."))
    from contrast_manager import Manager,Batch
    from check_styles import settle
    doc.tabs.setCurrentWidget(doc.pages[counts])
    assert not doc.manager_button.isHidden()
    def confirm(d):
        d.method.setCurrentIndex(d.method.findData("limma"))
        d.design = dict(sheet=info,weights=dict(Control=-1,Low=1,High=0))
        d.update_method()
        d.unit.setText("sample")
        d.confirm.setChecked(True)
        d.accept()
        return d.result()
    def pairs(d):
        d.generate(True)
        assert d.grid.rowCount()==2
        d.generate(False)
        d.accept()
        return d.result()
    with patch.object(Manager,"exec",return_value=2),patch.object(Batch,"exec",pairs),patch.object(Analyze,"exec",confirm),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        doc.manage_contrasts()
    keys = doc.book.models_for(info)
    assert len(keys)==3
    print("batch OK",flush=True)
    def compare(d):
        for i in range(3):
            d.grid.item(i,0).setCheckState(Qt.CheckState.Checked)
        return 1
    with patch.object(Manager,"exec",compare),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        doc.manage_contrasts()
    report = doc.results
    joint = doc.analysis
    loop = QEventLoop()
    report.refreshed.connect(loop.quit)
    QTimer.singleShot(120000,loop.quit)
    if report.job:
        loop.exec()
    assert report.snapshot,report.message.text()
    print(report.tables["Summary"],flush=True)
    graphs = [doc.current]
    with patch("analyze.Report.start",side_effect=AssertionError("refit")):
        for view in ["effects","upset","venn"]:
            doc.variant.click()
            combo = doc.graph_panel.view
            combo.setCurrentIndex(combo.findData(view))
            settle(doc)
            assert doc.book.items[doc.current]["appearance"]["view"]==view
            graphs.append(doc.current)
        filename = dest/"Joint.zip"
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(filename),"")):
            doc.export_graph.click()
        with ZipFile(filename) as z:
            assert len(z.read("contrasts/Features.csv").splitlines())==401
            assert len(z.read("contrasts/Intersection.csv").splitlines())==12
            assert "contrasts/Regions.csv" in z.namelist()
        assert doc.extract_button.isEnabled()
        doc.extract_button.click()
        copied = doc.book.items[doc.current]
        assert copied["layout"]=="Counts" and len(copied["rows"])==11
        assert {row[0] for row in copied["rows"]}=={row[0] for row in report.tables["Intersection"][1:]}
    page = dict(new_layout(),name="Joint",kind="layout",id=str(uuid4()),
                width=300,height=236,uniform=dict(font_pt=8,stroke_pt=.8))
    for i,g in enumerate(graphs):
        page["panels"].append(dict(graph=g,x=4+148*(i%2),y=4+116*(i//2),w=144,h=112))
    data = doc.data()
    data["objects"].append(page)
    write_project(dest/"project",data,None)
    doc.dirty = False
    w.close()
    with patch("analyze.Report.start",side_effect=AssertionError("refit")):
        w = Studio(state)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_path(dest/"project")
        doc = w.active
        p = doc.pages[page["id"]]
        doc.tabs.setCurrentWidget(p)
        w.show()
        QApplication.processEvents()
        for ext in ("png","pdf","svg"):
            out = dest/("Joint."+ext)
            p.job.start(out)
            wait(p.job)
            assert out.is_file() and len(p.job.images)==len(graphs),p.job.message
        print(p.job.checks())
        assert doc.pages[joint].snapshot,doc.pages[joint].message.text()
        previous = doc.book.items[joint]["plan"]["joint"]
        dialog = Manager(doc,doc.book.items[counts],previous)
        assert dialog.plan()["joint"]==previous
        dialog.grid.item(2,4).setCheckState(Qt.CheckState.Unchecked)
        dialog.exact.setChecked(True)
        assert dialog.plan()["joint"]==dict(previous,mask="110",exact=True)
        dialog.deleteLater()
        obj = doc.book.items[keys[0]]
        doc.book.analysis(counts,obj["name"],obj["plan"],keys[0])
        doc.update_branch(keys[0])
        assert not doc.pages[joint].snapshot and doc.pages[keys[1]].snapshot
        doc.pages[info].item(0,1).setText("Changed")
        assert len(doc.book.models_for(info))==3
        assert all(not doc.pages[k].snapshot for k in doc.book.models_for(info))
        doc.dirty = False
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]).resolve(),Path(tmp))
