"""Real R PlantGrowth -> Excel -> Studio -> independent reference -> SVG -> fresh Studio -> live CLI."""
import base64
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from check_plant_audit import audit,read

from openpyxl import Workbook
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QMessageBox,QTableWidgetSelectionRange
from studio import Studio
from table_import import ImportTable
from clean_dialog import Cleanup
from analyze import Analyze
from check_native_layers import wait
from check_styles import settle
from check_layout import wait as layout_wait
from check_live_bridge import wait as communicate
from native_ui import publish


def capture(widget,path):
    widget.show()
    QApplication.processEvents()
    assert widget.grab().scaledToWidth(1300,Qt.TransformationMode.SmoothTransformation).save(str(path))


def import_data(host,root,reference):
    raw = read(reference/"raw.csv")
    path = root/"PlantGrowth.xlsx"
    book = Workbook()
    book.active.title = "Notes"
    book.active.append(["Source","Observations"])
    book.active.append(["R datasets::PlantGrowth",len(raw)])
    sheet = book.create_sheet("Weights")
    sheet.append(["Group","Dry weight"])
    for i,r in enumerate(raw):
        g,v = r["group"],float(r["weight"])
        if i in (1,10,25):
            g = " "+g+" "
        if i in (0,14,23):
            v = (" %.2f "%v).replace(".",",").translate(str.maketrans("0123456789","０１２３４５６７８９"))
        sheet.append([g,v])
    book.save(path)
    book.close()
    original = path.read_bytes()
    dialog = ImportTable(host,path)
    dialog.sheet.setCurrentText("Weights")
    dialog.target.setCurrentIndex(1)
    assert dialog.ok.isEnabled() and "待清洗" in dialog.note.text(),dialog.note.text()
    capture(dialog,root/"import.png")
    folder = root/"project"
    folder.mkdir()
    with patch.object(host,"choose",return_value=folder):
        dialog.accept()
    assert dialog.result(),dialog.note.text()
    doc = host.active
    grid = doc.table
    assert grid.kind=="Long" and len(grid.state[1])==30
    before = grid.state
    grid.clearSelection()
    grid.setRangeSelected(QTableWidgetSelectionRange(0,0,29,1),True)
    clean = Cleanup(grid)
    clean.widths.setChecked(True)
    clean.decimal.setChecked(True)
    assert clean.changes.rowCount()==6,clean.note.text()
    capture(clean,root/"cleanup.png")
    clean.apply()
    grid.step()
    assert grid.state==before
    grid.step(True)
    assert [(g,float(v)) for g,v in grid.state[1]]==[(r["group"],float(r["weight"])) for r in raw]
    assert original==path.read_bytes()
    print("PASS Excel second sheet, 6 reviewed edits, undo/redo, all 30 records and untouched workbook",flush=True)
    return doc.current


def analyze(doc,table,method,root):
    doc.tabs.setCurrentWidget(doc.pages[table])
    def setup(d):
        assert d.method.currentData()==method
        d.error.setCurrentText("95% CI")
        d.annotation.setCurrentIndex(d.annotation.findData("brackets" if method=="welch" else "none"))
        d.unit.setText("plant")
        d.confirm.setChecked(True)
        d.name.setText("One-way ANOVA" if method=="oneway" else "Welch tests - Holm")
        d.make_graph.setChecked(True)
        d.accept()
        return d.result()
    with patch.object(Analyze,"exec",setup):
        doc.analyze(preset=method)
    graph = doc.current
    uid = doc.book.items[graph]["source"]
    report = doc.pages[uid]
    wait(lambda:report.job is None)
    assert report.snapshot,report.message.text()
    folder = Path(report.tmp.name)
    for name in ("analysis.json","estimates.csv","comparisons.csv"):
        copyfile(folder/name,root/(method+"-"+name))
    print(method,read(folder/"estimates.csv")[0],read(folder/"comparisons.csv")[:1],flush=True)
    if method=="oneway":
        print(json.loads((folder/"analysis.json").read_text("utf8"))["diagnostics"][0]["anova"][0],flush=True)
    return uid,graph


def graph_style(doc,key,title,flags,root):
    doc.tabs.setCurrentWidget(doc.pages[key])
    panel = doc.graph_panel
    names = panel.layers.names
    assert names==["ctrl","trt1","trt2"],names
    obj = doc.book.items[key]
    doc.book.change(key,name=title)
    doc.update_branch(key)
    fine = dict(panel.fine.data,layers={n:flags for n in names},
                colors=dict(zip(names,["#263E5A","#AD522A","#209F8F"])))
    if "density" in flags:
        fine["native"] = dict(groups={n:dict(density=dict(wing="left"),points=dict(
            packing="right",shift=19,scale=75,aligned=True)) for n in names})
    else:
        fine["native"] = dict(groups={n:dict(box=dict(shift=-20,scale=65,aligned=True),
            points=dict(packing="right",shift=16,scale=80,aligned=True)) for n in names})
    publish(panel,fine)
    if "box" in flags:
        settle(doc)
        panel.title.setText("One-way ANOVA")
    settle(doc)
    source = Path(doc.plot.rendered.name)
    for ext in ("svg","png"):
        copyfile(source/("out."+ext),root/(title+"."+ext))
    return obj["source"]


def layout(doc,graphs,root):
    with patch("pages.QInputDialog.getText",return_value=("Figure 1",True)):
        doc.manage("layout")
    page = doc.tabs.currentWidget()
    page.change(width=180,height=89,labels=True,uniform=dict(share_y=True,family="Arial",font_pt=8,stroke_pt=.8),
        panels=[dict(graph=k,x=3+88*i,y=3,w=86,h=83) for i,k in enumerate(graphs)])
    layout_wait(page.job)
    assert len(page.job.images)==2,page.job.message
    for ext in ("svg","png"):
        out = root/("Figure-1."+ext)
        page.job.start(out)
        layout_wait(page.job)
        assert out.is_file(),page.job.message
    assert not page.job.issues,page.job.issues
    return doc.current


def live(doc,python,root):
    bridge = doc.chat.bridge
    bridge.mode.setCurrentIndex(1)
    bridge.canvas.setChecked(True)
    bridge.results.setChecked(True)
    bridge.start.click()
    assert bridge.key,bridge.note.text()
    def call(body=None,bad=False):
        p = subprocess.Popen([python,"-I",str(Path(__file__).resolve().parents[1]/"figure.py"),
                "live","-" if body else "state"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,env=dict(os.environ,SFK_SESSION=bridge.key,SCI_FIG_QT_PYTHON=sys.executable))
        if body:
            p.stdin.write(json.dumps(body).encode())
            p.stdin.close()
            p.stdin = None
        raw,err = communicate(p)
        assert bool(p.returncode)==bad,(raw[:250],err[-300:])
        return json.loads(raw)
    try:
        state = call()
        assert state["target"]==doc.current and state["writable"]
        assert "results" in state["context"],list(state["context"])
        image = call(dict(action="canvas",revision=state["revision"]))
        (root/"handoff.png").write_bytes(base64.b64decode(image["png"]))
        req = dict(action="preview",revision=state["revision"],command=dict(op="graph",style=dict(title="Plant dry weight")))
        before = doc.data()
        assert not call(req)["applied"] and before==doc.data()
        req["action"] = "apply"
        assert call(req)["applied"]
        settle(doc)
        assert doc.book.items[doc.current]["appearance"]["title"]=="Plant dry weight"
        copyfile(Path(doc.plot.rendered.name)/"out.svg",root/"handoff-after.svg")
        assert "Plant dry weight" in (root/"handoff-after.svg").read_text("utf8")
        assert "error" in call(req,True)
        doc.graph_panel.travel("undo")
        settle(doc)
        assert doc.data()==before
        print("PASS CLI read results and canvas, preview, apply, stale rejection, human undo",flush=True)
    finally:
        bridge.stop()


def run(host,root,reference):
    table = import_data(host,root,reference)
    doc = host.active
    a,g1 = analyze(doc,table,"oneway",root)
    b,g2 = analyze(doc,table,"welch",root)
    graph_style(doc,g1,"Box and points",["box","points"],root)
    graph_style(doc,g2,"Half violin",["density","half","points"],root)
    page = layout(doc,[g1,g2],root)
    capture(host,root/"layout.png")
    assert host.persist(doc)
    return table,a,b,g1,g2,page,doc.data()


def reopen(host,root,ids,python):
    table,a,b,g1,g2,page,data = ids
    host.open_path(root/"project")
    doc = host.active
    assert doc.data()==data
    assert all(doc.pages[k].snapshot for k in (a,b))
    doc.tabs.setCurrentWidget(doc.pages[page])
    job = doc.pages[page].job
    layout_wait(job)
    job.start(root/"reopened.svg")
    layout_wait(job)
    assert (root/"reopened.svg").exists()
    doc.tabs.setCurrentWidget(doc.pages[g2])
    settle(doc)
    live(doc,python,root)
    assert data==doc.data()
    doc.tabs.setCurrentWidget(doc.pages[table])
    doc.table.item(0,1).setText("4.21")
    assert not doc.pages[a].snapshot and not doc.pages[b].snapshot
    job.start(root/"stale.svg")
    assert not (root/"stale.svg").exists() and not job.images
    print("PASS fresh project load, snapshots, SVG re-export and stale export protection",flush=True)


def warning(*args,**kwargs):
    raise AssertionError(str(args[-1]))


if __name__=="__main__":
    app = QApplication([])
    root,reference = [Path(arg).resolve() for arg in sys.argv[1:3]]
    root.mkdir()
    with patch.object(QMessageBox,"warning",side_effect=warning):
        for phase in ("create","reopen"):
            with TemporaryDirectory() as tmp:
                host = Studio(tmp)
                host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
                host.resize(1510,880)
                host.show()
                try:
                    if phase=="create":
                        ids = run(host,root,reference)
                    else:
                        with patch("analyze.Report.start",side_effect=AssertionError("unexpected recompute")):
                            reopen(host,root,ids,sys.argv[3])
                finally:
                    for doc in host.projects.values():
                        doc.dirty = False
                    host.close()
                    host.deleteLater()
                    app.processEvents()
    audit(root,reference)
