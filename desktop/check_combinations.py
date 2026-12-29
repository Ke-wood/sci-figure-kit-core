"""All groups can use any preset or a truly independent layer stack."""
from check_canvas import QApplication,Studio,TemporaryDirectory,patch,read_project,settle,Path,sys,Qt
from projects import write_project


def check(doc,dest):
    uid = next(k for k,g in doc.book.items.items() if g.get("appearance",{}).get("fine",{}).get("layers"))
    doc.tabs.setCurrentWidget(doc.pages[uid])
    settle(doc)
    layers = doc.graph_panel.layers
    dest.mkdir(exist_ok=True)
    def test(label,key,points,errors):
        layers.preset(layers.quick.findText(label))
        settle(doc)
        hits = doc.plot.hits
        assert {h[1] for h in hits if h[0]=="point"}==set(points)
        assert sum(h[0]=="error" for h in hits)==errors
        assert all("Mean ±" not in h[3] for h in hits) if not errors else True
        doc.plot.external.save(str(dest/(key+".png")))
        layers.grab().save(str(dest/(key+"-controls.png")))
        doc.variant.click()
        settle(doc)
    test("仅散点","Points",layers.names,0)
    test("仅柱","Bars",[],0)
    test("柱＋箱线","BarBox",[],0)
    layers.scope.setCurrentIndex(layers.scope.findText("Control"))
    test("仅散点","Mixed",["Control"],0)
    layers.boxes[None,"no_error"].click()
    settle(doc)
    assert any(h[0]=="error" for h in doc.plot.hits)
    assert not layers.boxes[None,"no_center"].isChecked()
    write_project(dest/"project",doc.data(),None)
    assert read_project(dest/"project")[0]
    print("OK point only, bar only, bar + box, independent groups, intervals without center")


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1600,1000)
        try:
            w.active.populate(read_project(Path(sys.argv[1]))[0])
            w.show()
            check(w.active,Path(sys.argv[2]))
        finally:
            w.active.dirty = False
            w.close()
