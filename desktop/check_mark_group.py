"""Qt acceptance for cross-category movement and mirrored distributions."""
from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import QPoint,Qt
from PySide6.QtTest import QTest
from mark_group import keys,select
from mark_drag import bounds,binding
from projects import write_project,read_project
from check_styles import settle


def verify_group(host,out,verify_svg,report,rows):
    d = host.active
    p,panel,tree = d.plot,d.graph_panel,d.layer_tree
    before = deepcopy(d.book.items[d.current])
    left = Qt.MouseButton.LeftButton
    ctrl = Qt.KeyboardModifier.ControlModifier
    a,b = "bar:Control","points:High"
    rect = bounds(p,a)
    pos = (rect.center()+QPoint(0,round(rect.height()*.27))).toPoint()
    select(p,[])
    QTest.mouseClick(p,left,pos=pos)
    point = bounds(p,b).center().toPoint()
    QTest.mouseClick(p,left,ctrl,pos=point)
    assert set(keys(p))=={a,b},keys(p)
    tree.sync()
    assert tree.nodes["native",b].isSelected()
    end = pos+QPoint(-20,35)
    def drag(cancel=False,refresh=False):
        QTest.mousePress(p,left,pos=pos)
        assert p.mark_drag and len(p.mark_drag["items"])==2
        QTest.mouseMove(p,end,20)
        tree.sync()
        if cancel:
            QTest.keyClick(p,Qt.Key.Key_Escape)
        elif refresh:
            p.marks = p.marks.copy()
        else:
            grab("joint")
        QTest.mouseRelease(p,left,pos=end)
    def grab(name):
        assert host.grab().scaledToWidth(1100,Qt.TransformationMode.SmoothTransformation).save(str(out/(name+".png")))
    from bundle_ui import Manager
    from native_bundles import membership
    dialog = Manager(p)
    for op,name in (("create","Joint"),("rename","Control + High"),("lock","")):
        dialog.name.setText(name)
        dialog.action(op)
        settle(d)
    assert membership(panel.fine.data)[a]["locked"]
    dialog.reject()
    select(p,[])
    QTest.mousePress(p,left,pos=pos)
    assert set(keys(p))=={a,b} and not p.mark_drag
    QTest.mouseRelease(p,left,pos=end)
    tree.sync()
    grab("locked")
    write_project(out/"grouped-project",d.data(),None)
    assert read_project(out/"grouped-project")[0]==d.data()
    dialog = Manager(p)
    dialog.action("remove")
    settle(d)
    assert not membership(panel.fine.data)
    for _ in range(4):
        panel.travel("undo")
    settle(d)
    assert d.book.items[d.current]==before
    dialog.reject()
    select(p,[a,b])
    print("PASS bundle membership, rename, locked drag, persistence, ungroup and undo")
    drag(refresh=True)
    assert d.book.items[d.current]==before and not p.mark_drag
    drag(cancel=True)
    assert d.book.items[d.current]==before
    select(p,[a,b])
    old = [binding(panel.fine.data,k)[1] for k in (a,b)]
    drag()
    settle(d)
    delta = [binding(panel.fine.data,k)[1]-x for k,x in zip((a,b),old)]
    assert delta[0]==delta[1]!=0,delta
    panel.travel("undo")
    settle(d)
    assert d.book.items[d.current]==before
    select(p,[])
    QTest.mousePress(p,left,pos=QPoint(3,3))
    corner = QPoint(p.width()-4,p.height()-4)
    QTest.mouseMove(p,corner,15)
    QTest.mouseRelease(p,left,pos=corner)
    assert set(keys(p))==set(p.marks) and len(keys(p))>=15,keys(p)
    def layout(mode):
        tree.action.setCurrentIndex(tree.action.findData(mode))
        tree.apply_marks()
        settle(d)
        assert len(keys(p))>=15,keys(p)
    chosen = ["points:Low","box:Low"]
    for mode,sign in (("zone_left",-1),("zone_right",1)):
        select(p,chosen)
        tree.sync()
        tree.action.setCurrentIndex(tree.action.findData(mode))
        tree.apply_marks()
        settle(d)
        assert all(sign*binding(panel.fine.data,k)[1]>0 for k in chosen)
        assert panel.fine.data["native"]["groups"]["High"]==before["appearance"]["fine"]["native"]["groups"]["High"]
        panel.travel("undo")
        settle(d)
        assert d.book.items[d.current]==before
    tree.all_marks()
    layout("even")
    for group in ("Control","Low","High"):
        shifts = sorted(binding(panel.fine.data,k)[1] for k in keys(p) if k.endswith(":"+group))
        assert len(set(v-u for u,v in zip(shifts,shifts[1:])))==1,shifts
    for mode,sign in (("left",-1),("right",1)):
        layout(mode)
        for group in ("Control","Low","High"):
            def cx(role):
                return bounds(p,role+":"+group).center().x()
            assert sign*(cx("points")-cx("box"))>0 and sign*(cx("density")-cx("box"))<0
        svg = (Path(p.rendered.name)/"out.svg").read_bytes()
        verify_svg(svg,Path(report.tmp.name),rows)
        (out/(mode+".svg")).write_bytes(svg)
        select(p,[])
        QTest.qWait(250)
        grab(mode)
        write_project(out/(mode+"-project"),d.data(),None)
        assert read_project(out/(mode+"-project"))[0]==d.data()
        tree.all_marks()
    for _ in range(3):
        panel.travel("undo")
    settle(d)
    assert d.book.items[d.current]==before
    select(p,[])
    print("PASS Ctrl, marquee, simultaneous drag, refresh cancellation, equal spacing, mirrored sections and atomic undo")
