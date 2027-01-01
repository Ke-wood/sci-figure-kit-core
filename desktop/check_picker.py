"""Real asynchronous picker, linked source and cancellation smoke test."""
from check_styles import QApplication, Studio, Qt, settle, patch, Path, TemporaryDirectory, monotonic
from chart_picker import Picker, open_picker
from linked import linked_sample
from projects import read_project,write_project
import sys


def pick(d):
    d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    d.show()
    start = monotonic()
    while d.proc.state().value:
        QApplication.processEvents()
        assert monotonic()-start<90
    d.receive()
    assert all(b.isEnabled() for b in d.cards),[b.toolTip() for b in d.cards]
    panel = d.results
    assert panel.table.model().rowCount()>0 and panel.preview.source is not None
    for i in range(panel.choice.count()):
        panel.choice.setCurrentIndex(i)
        assert panel.table.model().rows is panel.tables[panel.choice.currentData()]
    panel.choice.setCurrentIndex(0)
    if dest and not d.apply.isVisible():
        d.grab().save(str(dest/"Picker.png"))
    if key.startswith(("personal/","mod/")):
        d.origin.setCurrentIndex(d.origin.findData(key.split("/")[0]))
        assert all(b.isHidden()==(not k.startswith(key.split("/")[0]+"/")) for k,b in zip(d.items,d.cards))
        QApplication.processEvents()
        first = next(b for b in d.cards if not b.isHidden())
        assert first.isVisible() and first.y()<40,first.geometry()
        if dest:
            d.grab().save(str(dest/(key.split("/")[0]+".png")))
        d.origin.setCurrentIndex(0)
    d.search.setText("no-matching-chart-123")
    assert panel.preview.source is None
    assert d.index is None and not d.create.isEnabled() and not d.apply.isEnabled()
    d.search.setText(key)
    assert d.index is not None and not d.cards[d.index].isHidden()
    d.search.clear()
    d.cards[list(d.items).index(key)].click()
    assert panel.preview.source and not panel.preview.source.isNull()
    if key=="model_roc":
        assert "Validation" in panel.tables
        panel.choice.setCurrentIndex(panel.choice.findData("Validation"))
        QApplication.processEvents()
        d.grab().save(str(Path(sys.argv[1])/"Logistic.png"))
    (d.apply if key=="box" else d.create).click()
    return d.result()


if __name__=="__main__":
    app = QApplication([])
    dest = Path(sys.argv[1]) if len(sys.argv)>1 else None
    if dest:
        dest.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError),patch(
            "chart_picker.QMessageBox.warning",side_effect=lambda *a:(_ for _ in ()).throw(AssertionError(a[-1]))):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        doc = w.active
        data = linked_sample()
        rows = data["objects"][0]["rows"]
        rows.extend([[g,str(float(v)+.45)] for g,v in rows])
        doc.populate(data)
        w.show()
        table = next(iter(doc.book.items))
        doc.tabs.setCurrentWidget(doc.pages[table])
        doc.table.item(0,1).setText("8.4")
        before = doc.data()
        with patch.object(Picker,"exec",lambda d:(d.reject(),0)[1]):
            open_picker(doc)
        assert before==doc.data()
        with patch.object(Picker,"exec",pick):
            for key in ("raincloud","box"):
                open_picker(doc)
                settle(doc)
                assert doc.book.items[doc.current]["style"]==key
                assert doc.book.lineage(doc.current)[0]==table
            doc.graph_panel.undo.click()
            settle(doc)
            assert doc.book.items[doc.current]["style"]=="raincloud"
        controls = doc.graph_panel.layers
        controls.boxes[None,"box"].click()
        controls.boxes[None,"density"].click()
        controls.boxes["Control","bar"].click()
        controls.boxes["Low","box"].click()
        controls.boxes["High","density"].click()
        controls.boxes["Low","points"].click()
        settle(doc)
        assert {hit[1] for hit in doc.plot.hits if hit[0]=="point"}=={"Control","High"}
        key = "custom"
        saved = doc.book.items[doc.current]["appearance"]["fine"]["layers"]
        with patch.object(Picker,"exec",pick):
            open_picker(doc)
            settle(doc)
        assert doc.book.items[doc.current]["appearance"]["fine"]["layers"]==saved
        if dest:
            doc.plot.external.save(str(dest/"Layers.png"))
            write_project(dest/"project",doc.data(),None)
            assert read_project(dest/"project")[0]
        from shape_library import capture,Shapes
        from shape_catalog import ShapeCatalog
        folder = doc.styles.library.directory
        saved_graph = doc.book.items[doc.current]
        Shapes(folder).save("Columns",capture(saved_graph,["Control"]))
        ShapeCatalog(folder).save("Columns",dict(category="Grouped",favorite=True))
        with patch.object(Picker,"exec",pick):
            key = "personal/Columns"
            open_picker(doc)
            settle(doc)
            applied = doc.book.items[doc.current]["appearance"]["fine"]["layers"]
            assert all(v==saved["Control"] for v in applied.values()) and len(applied)==3
            key = "mod/sci-figure/bars"
            open_picker(doc)
            settle(doc)
            assert doc.book.items[doc.current]["extensions"][-1]["id"]=="sci-figure/bars"
            assert doc.book.lineage(doc.current)[0]==table
        print("OK built-in, personal, Mod filtering, trace and linked creation")
        if len(sys.argv)>2:
            doc.populate(read_project(Path(sys.argv[2]))[0])
            source = next(k for k,o in doc.book.items.items() if o["kind"]=="analysis")
            doc.tabs.setCurrentWidget(doc.pages[source])
            key = "model_roc"
            dest = None
            with patch.object(Picker,"exec",pick):
                open_picker(doc)
                settle(doc)
            assert doc.book.items[doc.current]["appearance"]["view"]==key
        doc.dirty = False
        w.close()
        print("OK gallery and undo")
