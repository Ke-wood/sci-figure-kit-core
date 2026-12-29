"""Direct editing in the actual graph view and publication exports."""
from check_canvas import (QPoint,Qt,QTest,LEFT,gesture,Studio,QApplication,TemporaryDirectory,
                          patch,read_project,settle,Path,sys)
from canvas_edit import apply_labels
from projects import write_project


def run(doc,dest):
    uid = next(k for k,g in doc.book.items.items() if g.get("appearance",{}).get("fine",{}).get("layers"))
    doc.tabs.setCurrentWidget(doc.pages[uid])
    settle(doc)
    panel,plot = doc.graph_panel,doc.plot
    panel.layers.legend.click()
    panel.title.setText("Initial")
    settle(doc)
    gesture(plot,"title","title")
    QTest.keyClick(plot.editor,Qt.Key.Key_Escape)
    assert panel.title.text()=="Initial"
    for kind,key,value in [("title","title","Exposure response"),("text","0:y","Response (mg/L)")]:
        gesture(plot,kind,key)
        assert plot.editor
        plot.editor.setText(value)
        QTest.keyClick(plot.editor,Qt.Key.Key_Return)
        settle(doc)
    def pos(k):
        return plot.box(next(h for h in plot.hits if h[1]==k)).center().toPoint()
    legend = next(h[1] for h in plot.hits if h[0]=="legend")
    start = pos(legend)
    gesture(plot,"legend",legend,QPoint(45,32))
    settle(doc)
    assert (pos(legend)-start-QPoint(45,32)).manhattanLength()<6,(pos(legend),start)
    for k in ("title","0:y"):
        QTest.mouseClick(plot,LEFT,Qt.KeyboardModifier.ControlModifier,pos(k))
    assert plot.chosen=={"title","0:y"},plot.chosen
    apply_labels(plot,plot.chosen,dict(size=11,color="#224060",bold=True))
    settle(doc)
    panel.undo.click()
    settle(doc)
    assert "color" not in panel.fine.data["labels"]["0:y"]
    panel.redo.click()
    settle(doc)
    svg = Path(plot.rendered.name,"out.svg").read_text("utf8")
    assert all(t in svg for t in ("#224060","Response (mg/L)","Exposure response"))
    dest.mkdir(exist_ok=True)
    plot.external.save(str(dest/"Layers.png"))
    write_project(dest/"project",doc.data(),None)
    assert read_project(dest/"project")[0]
    print("OK direct editing")


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1550,970)
        try:
            w.active.populate(read_project(Path(sys.argv[1]))[0])
            w.show()
            run(w.active,Path(sys.argv[2]))
        finally:
            w.active.dirty = False
            w.close()
