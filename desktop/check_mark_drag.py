"""Exercise pointer drags against an actual Qt graph and worker-generated sprites."""
from PySide6.QtCore import QPoint,Qt
from PySide6.QtTest import QTest
from pathlib import Path
from copy import deepcopy
from mark_drag import bounds,knobs
from check_styles import settle


def verify(host,out,verify_svg,report,rows):
    d = host.active
    page = d.plot
    panel = d.graph_panel
    tree = d.layer_tree
    before = deepcopy(d.book.items[d.current])
    tree.direct.setChecked(True)
    settle(d)
    assert d.book.items[d.current]==before
    assert page.marks and all(not v[-1].isNull() for v in page.marks.values()),panel.note.text()
    key = "bar:Control"
    def start():
        b = bounds(page,key)
        return (b.center()+QPoint(0,round(b.height()*.27))).toPoint()
    def gesture(pos,dx,dy,cancel=False,capture=None):
        end = pos+QPoint(dx,dy)
        QTest.mousePress(page,Qt.MouseButton.LeftButton,pos=pos)
        assert page.mark_drag and page.mark_drag["key"]==key,(page.mark_drag,key)
        QTest.mouseMove(page,end,15)
        if capture:
            assert page.mark_drag["old"]!=page.mark_drag["new"]
            assert host.grab().scaledToWidth(1100,Qt.TransformationMode.SmoothTransformation).save(str(out/capture))
        if cancel:
            QTest.keyClick(page,Qt.Key.Key_Escape)
        QTest.mouseRelease(page,Qt.MouseButton.LeftButton,pos=end)
    gesture(start(),-19,20,True)
    assert d.book.items[d.current]==before
    gesture(start(),0,0)
    assert page.palette_bar.isVisible()
    for hit in page.hits:
        if hit[:2]==["group","Control"] and page.box(hit).height()<40:
            assert not page.palette_bar.geometry().intersects(page.box(hit).toAlignedRect())
    assert host.grab().scaledToWidth(1100,Qt.TransformationMode.SmoothTransformation).save(str(out/"toolbar.png"))
    gesture(start(),-19,24,capture="drag.png")
    settle(d)
    one = deepcopy(d.book.items[d.current])
    assert one!=before
    assert panel.fine.data["native"]["groups"]["Control"]["bar"]["shift"]<0
    edge = knobs(bounds(page,key))[1].center().toPoint()
    gesture(edge,-16,0,capture="resize.png")
    settle(d)
    assert panel.fine.data["native"]["groups"]["Control"]["bar"]["scale"]<100
    svg = (Path(page.rendered.name)/"out.svg").read_bytes()
    verify_svg(svg,Path(report.tmp.name),rows)
    (out/"dragged.svg").write_bytes(svg)
    from projects import write_project,read_project
    write_project(out/"dragged-project",d.data(),None)
    assert read_project(out/"dragged-project")[0]==d.data()
    panel.travel("undo")
    assert d.book.items[d.current]==one
    panel.travel("undo")
    assert d.book.items[d.current]==before
    panel.travel("redo")
    assert d.book.items[d.current]==one
    panel.travel("undo")
    settle(d)
    from check_mark_group import verify_group
    verify_group(host,out,verify_svg,report,rows)
    tree.direct.setChecked(False)
    settle(d)
    assert d.book.items[d.current]==before
    print("PASS drag, resize, cancel, floating controls and undo/redo")
