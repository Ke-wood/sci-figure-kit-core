"""Synthetic Welch graph with native layers. No user files or settings."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch
import sys
import csv
import xml.etree.ElementTree as ET
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from linked_status import recompute,QMessageBox
from projects import write_project,read_project
from check_styles import settle


def wait(ready):
    end = monotonic()+120
    while not ready():
        QTest.qWait(40)
        assert monotonic()<end,"render timeout"


def verify_svg(svg,folder,rows):
    nodes = {n.get("id"):n for n in ET.fromstring(svg).iter() if n.get("id")}
    def tick(key):
        node = nodes[key]
        return float(node.find(".//{*}text").text),float(node.find(".//{*}use").get("y"))
    v,y = tick("ytick_1")
    w,z = tick("ytick_2")
    def value(pos):
        return v+(float(pos)-y)*(w-v)/(z-y)
    def table(name):
        with (folder/name).open(encoding="utf-8-sig") as file:
            return list(csv.DictReader(file))
    for i,estimate in enumerate(table("estimates.csv"),1):
        dots = nodes[f"sfk-axis-1-points-{i}-group-{i}"]
        actual = [value(t.get("y")) for t in dots.findall(".//{*}use")]
        expected = [float(n) for g,n in rows if g==estimate["x"]]
        assert len(actual)==len(expected)==8
        assert all(abs(a-b)<1e-5 for a,b in zip(sorted(actual),sorted(expected)))
        line = nodes[f"sfk-axis-1-error-{3*i-2}-group-{i}"].find("{*}path").get("d").split()
        for pos,key in zip((line[2],line[5]),("lower","upper")):
            assert abs(value(pos)-float(estimate[key]))<1e-5
    comparisons = table("comparisons.csv")
    assert len(comparisons)==3 and all(float(c["p_holm"])<.001 for c in comparisons)
    assert [n.find(".//{*}text").text for k,n in nodes.items() if k.startswith("sig-label-")]==["<0.001"]*3
    print("PASS SVG: 24 observations, 6 bounds, 3 adjusted labels")


def run(host,out):
    d = host.active
    source = d.book.lineage(d.current)[0]
    from copy import deepcopy
    initial = deepcopy(d.book.items[d.current])
    tree = d.layer_tree
    d.sections["objects"].expand()
    tree.sync()
    tree.direct.setChecked(True)
    wait(lambda:not d.graph_panel.job and not d.graph_panel.waiting and not d.graph_panel.delay.isActive())
    assert "points:Control" in d.plot.marks,d.graph_panel.note.text()
    tree.direct.setChecked(False)
    assert d.book.items[d.current]==initial and not d.plot.marks
    print("PASS original fast preview restored without appearance changes")
    d.book.change(source,rows=[[g,str(base+j)] for g,base in zip(("Control","Low","High"),(10,16,22)) for j in (0,2,1,4,3,2,1,3)])
    d.update_branch(source)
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
    from native_ui import Editor
    panel = d.graph_panel
    panel.fine.set_value("colors",dict(Control="#0072B2",Low="#D55E00",High="#008365"))
    tree = d.layer_tree
    d.sections["objects"].expand()
    tree.sync()
    assert ("native","bar:Control") in tree.nodes
    panel.layers.toggle(None,"box",True)
    panel.layers.toggle(None,"density",True)
    panel.layers.toggle(None,"half",True)
    def set_layer(key,ink,alpha,on=True):
        dialog = Editor(panel,key)
        if key=="points:High":
            dialog.fields["shift"].setValue(22)
            dialog.fields["scale"].setValue(75)
            dialog.packing.setCurrentIndex(dialog.packing.findData("right"))
            dialog.scope.setCurrentIndex(1)
        if key!="points:High":
            dialog.color.setText(ink)
        dialog.fields["alpha"].setValue(alpha)
        dialog.show_layer.setChecked(on)
        dialog.apply()
        assert dialog.result(),dialog.note.text()
    set_layer("bar:Control","#468abb",32)
    set_layer("box:Low","#195b47",95)
    set_layer("points:High","#933c14",90)
    set_layer("error:High","#992955",95)
    set_layer("sig:","#254575",90,False)
    settle(d)
    assert not any(h[0]=="sig" for h in d.plot.hits)
    panel.travel("undo")
    settle(d)
    assert any(h[0]=="sig" for h in d.plot.hits)
    panel.travel("redo")
    set_layer("sig:","#254575",90)
    settle(d)
    hits = {h[1] for h in d.plot.hits if h[0]=="native"}
    assert {"bar:Control","box:Low","points:High","error:High","density:Low"}<=hits,hits
    tree.sync()
    d.side.widget(0).reveal(d.sections["objects"])
    QTest.qWait(250)
    assert host.grab().scaledToWidth(1100,Qt.TransformationMode.SmoothTransformation).save(str(out/"graph.png"))
    svg = (Path(d.plot.rendered.name)/"out.svg").read_bytes()
    verify_svg(svg,Path(report.tmp.name),d.book.items[source]["rows"])
    for token in (b"sfk-axis-1-density",b"sfk-axis-1-box",b"sig-label-",b"#992955",b"#468abb"):
        assert token in svg,token
    (out/"figure.svg").write_bytes(svg)
    from check_mark_drag import verify
    verify(host,out,verify_svg,report,d.book.items[source]["rows"])
    from native_stack import Stack,KEY
    from PySide6.QtCore import QModelIndex
    assert len(d.plot.comparisons)==3
    pair = next(iter(d.plot.comparisons))
    set_layer("comparison:"+pair,"#216893",95,False)
    settle(d)
    assert len({h[1] for h in d.plot.hits if h[0]=="sig"})==2
    assert pair in d.plot.comparisons
    set_layer("comparison:"+pair,"#216893",95)
    stack = Stack(panel)
    stack.group.setCurrentText("Control")
    stack.list.setCurrentRow(next(i for i in range(stack.list.count()) if stack.list.item(i).data(KEY)=="error"))
    stack.duplicate()
    assert stack.list.model().moveRow(QModelIndex(),0,QModelIndex(),2)
    assert stack.extra[0]["style"]["z"]==stack.list.count()-1
    stack.apply()
    editor = Editor(panel,"copy0:Control")
    editor.fields["shift"].setValue(-22)
    editor.color.setText("#a93344")
    editor.apply()
    settle(d)
    assert any(h[1]=="copy0:Control" for h in d.plot.hits)
    assert len({h[1] for h in d.plot.hits if h[0]=="sig"})==3
    original = d.book.items[a]["appearance"]["fine"]
    d.tabs.setCurrentWidget(report)
    b = d.linked_graph(uid,True)
    d.tabs.setCurrentWidget(d.pages[b])
    stack = Stack(panel)
    stack.group.setCurrentText("High")
    stack.sources.setCurrentIndex(next(i for i in range(stack.sources.count()) if tuple(stack.sources.itemData(i))==(a,"Control")))
    stack.borrow()
    stack.apply()
    settle(d)
    assert d.book.items[a]["appearance"]["fine"]==original
    target = (Path(d.plot.rendered.name)/"out.svg").read_bytes()
    (out/"copies.svg").write_bytes(target)
    nodes = {n.get("id"):n for n in ET.fromstring(target).iter() if n.get("id")}
    def bounds(copy):
        return next(n.find("{*}path").get("d").split() for k,n in nodes.items()
                    if k.startswith("sfk-axis-1-error-") and "-group-3" in k and ("-copy-" in k)==copy and n.find("{*}path") is not None)
    x,y = bounds(True),bounds(False)
    assert x[1]!=y[1] and x[2::3]==y[2::3]
    assert not any("-copy-" in k and "-group-1" in k for k in nodes)
    panel.travel("undo")
    assert not panel.fine.data.get("native",{}).get("extra")
    panel.travel("redo")
    settle(d)
    stack = Stack(panel)
    stack.group.setCurrentText("High")
    assert stack.grab().save(str(out/"stack.png"))
    stack.reject()
    print("PASS single comparison, layer order, duplicate editing, cross-group target bounds, undo/redo")
    assert report.snapshot["sha256"]==saved
    write_project(out/"project",d.data(),None)
    assert read_project(out/"project")[0]==d.data()
    print("PASS native layers, Welch snapshot, undo/redo, SVG and project")
    from check_shape_ui import verify
    verify(d,out,a,wait,verify_svg)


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
