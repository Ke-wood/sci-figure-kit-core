"""Exercise GMT import from a saved expression project without re-fitting it."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from PySide6.QtCore import QEventLoop,QTimer,Qt
from PySide6.QtWidgets import QApplication,QMessageBox,QDialogButtonBox
from check_layout import wait
from check_styles import settle
from layout_model import new_layout
from pathway_dialog import PathwayDialog
from projects import write_project
from studio import Studio


def run(source,dest,state):
    dest.mkdir()
    gmt = dest/"synthetic.gmt"
    terms = [("Signal A",range(1,27)),("Signal B",range(31,57)),("Mixed",range(16,49)),
             ("Subset",range(24,84)),("Background A",range(80,147)),("Background B",range(146,309))]
    gmt.write_text("".join(label+"\tSynthetic\t"+"\t".join(f"Gene_{i:04d}" for i in ids)+"\n"
                           for label,ids in terms),"utf8")
    w = Studio(state)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.open_path(source)
    w.show()
    doc = w.active
    upstream = next(k for k,v in doc.book.items.items() if v.get("plan",{}).get("method")=="deseq2")
    graphs = []
    for method,library,variant in [("ora","GO","bars"),("gsea","KEGG","curve")]:
        doc.tabs.setCurrentWidget(doc.pages[upstream])
        assert doc.pathway_button.isEnabled()
        def confirm(d):
            d.library.setCurrentText(library)
            d.mode.setCurrentIndex(d.mode.findData(method))
            with patch("pathway_dialog.QFileDialog.getOpenFileName",return_value=(str(gmt),"")):
                d.choose()
            assert d.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled(),d.status.text()
            return 1
        with patch.object(PathwayDialog,"exec",confirm),patch.object(QMessageBox,"warning",side_effect=AssertionError):
            doc.pathway()
        report = doc.results
        assert report is not doc.pages[upstream]
        loop = QEventLoop()
        report.refreshed.connect(loop.quit)
        QTimer.singleShot(90000,loop.quit)
        if report.job:
            loop.exec()
        assert report.snapshot and len(report.tables["Terms"])==7,report.message.text()
        print(method,report.tables["Summary"],flush=True)
        path = dest/(method+".zip")
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(path),"")):
            doc.export_graph.click()
        with ZipFile(path) as z:
            assert len(z.read("pathways/Terms.csv").splitlines())==7
        graphs.append(doc.current)
        with patch("analyze.Report.start",side_effect=AssertionError("refit")):
            doc.variant.click()
            combo = doc.graph_panel.view
            combo.setCurrentIndex(combo.findData(variant))
            settle(doc)
            assert doc.book.items[doc.current]["appearance"]["view"]==variant
            graphs.append(doc.current)
    page = dict(new_layout(),name="Synthetic gene sets",kind="layout",id=str(uuid4()),
                width=268,height=192,uniform=dict(font_pt=7.5,stroke_pt=.8))
    for i,graph in enumerate(graphs):
        page["panels"].append(dict(graph=graph,x=4+i%2*132,y=4+i//2*94,w=128,h=90))
    data = doc.data()
    data["objects"].append(page)
    data["draft"] = "Simulated counts and mock GO / KEGG sets for testing only."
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
            out = dest/("Pathways."+ext)
            p.job.start(out)
            wait(p.job)
            assert out.is_file() and len(p.job.images)==4,p.job.message
        print(p.job.checks())
        table = doc.pages[doc.book.items[upstream]["source"]]
        table.item(0,1).setText("99999")
        assert all(not doc.pages[k].snapshot for k in doc.book.pathways_for(upstream))
        doc.dirty = False
        w.close()


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp:
        run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(tmp))
