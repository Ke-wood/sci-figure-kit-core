"""Exercise the native SVG workflow and its project history with synthetic data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
from PySide6.QtCore import Qt,QPointF,QPoint
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from hybrid import svg_layer
from overlay_edit import stack,locate
from projects import write_project,read_project
from check_styles import settle


def check(w,out):
    doc = w.active
    page = doc.plot
    raw = '<svg viewBox="0 0 180 44"><rect id="box" x="4" y="8" width="12" height="12" fill="#117733"/><text id="name" x="24" y="20" font-size="15">Test label</text></svg>'
    layer = svg_layer(raw,extent=[.05,.65,.66,.98],name="Legend")
    doc.graph_panel.fine.set_value("hybrid",[layer])
    settle(doc)
    doc.sections["objects"].expand()
    tree = doc.layer_tree
    tree.sync()
    tree.nodes["hybrid","0"].setSelected(True)
    tree.modify("copy")
    assert len(stack(page))==2
    tree.modify("down")
    assert "副本" in stack(page)[0]["name"]
    tree.modify("toggle")
    settle(doc)
    tree.sync()
    assert not stack(page)[0]["visible"] and ("hybrid","0") in tree.nodes
    tree.vector.setChecked(True)
    def point():
        rect = page.box(next(h for h in page.hits if h[0]=="hybrid"))
        ratio = min(rect.width()/180,rect.height()/44)
        return (rect.center()+QPointF(-54,-7)*ratio).toPoint()
    pos = point()
    assert locate(page,QPointF(pos))[1].tag=="text"
    with patch("overlay_edit.QInputDialog.getText",return_value=("Edited sample",True)):
        QTest.mouseDClick(page,Qt.MouseButton.LeftButton,pos=pos)
    settle(doc)
    assert "Edited sample" in stack(page)[1]["svg"]
    pt = point()
    QTest.mousePress(page,Qt.MouseButton.LeftButton,pos=pt)
    QTest.mouseRelease(page,Qt.MouseButton.LeftButton,pos=pt+QPoint(15,12))
    settle(doc)
    assert "translate(" in stack(page)[1]["svg"]
    doc.graph_panel.undo.click()
    settle(doc)
    assert "translate(" not in stack(page)[1]["svg"]
    doc.graph_panel.redo.click()
    settle(doc)
    tree.sync()
    doc.side.widget(0).reveal(doc.sections["objects"])
    QTest.qWait(300)
    assert w.grab().scaledToWidth(950,Qt.TransformationMode.SmoothTransformation).save(str(out/"svg.png"))
    other = doc.book.create("graph","Copy target",doc.analysis)
    doc.make_page(other)
    doc.redraw([other])
    doc.tabs.setCurrentWidget(doc.pages[other])
    tree.sync()
    with patch("overlay_edit.QInputDialog.getItem",side_effect=lambda *a:(a[3][-1],True)):
        tree.modify("borrow")
    settle(doc)
    assert "Edited sample" in stack(doc.plot)[0]["svg"]
    assert stack(doc.plot)[0] is not doc.book.items[page.object_uid]["appearance"]["fine"]["hybrid"][1]
    doc.tabs.setCurrentWidget(page)
    write_project(out/"project",doc.data(),None)
    assert read_project(out/"project")[0]==doc.data()
    print("PASS overlay ordering, visibility, SVG text and drag, history and save")


if __name__=="__main__":
    app = QApplication([])
    out = Path(sys.argv[1])
    out.mkdir()
    with TemporaryDirectory() as tmp:
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1400,860)
        w.show()
        try:
            check(w,out)
        finally:
            w.active.dirty = False
            w.close()
