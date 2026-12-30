"""Exercise the real layer dialog, undo/redo, and portable vector project reload."""
from check_styles import QApplication,Qt,Studio,TemporaryDirectory,patch,read_project,settle,Path,sys
from PySide6.QtWidgets import QDialog,QPushButton,QFileDialog
from svg_ui import VectorEditor
from hybrid import import_layer


def check(host,root):
    doc = host.active
    data,_ = read_project(root/"native/project")
    doc.populate(data)
    doc.tabs.setCurrentWidget(doc.pages[data["objects"][2]["id"]])
    settle(doc)
    assert doc.graph_panel.hybrid.isVisible()
    def accept(dialog):
        if isinstance(dialog,VectorEditor):
            dialog.items["caption"].setSelected(True)
            dialog.inputs["text"].setText("Vector title")
            assert dialog.apply_fields(),dialog.info.text()
        else:
            for label in ["导入 SVG","编辑 SVG"]:
                next(b for b in dialog.findChildren(QPushButton) if b.text().startswith(label)).click()
        return 1
    with patch.object(QDialog,"exec",accept),patch.object(QFileDialog,"getOpenFileName",return_value=(str(root/"label.svg"),"SVG")):
        doc.graph_panel.hybrid.click()
    settle(doc)
    assert "Vector title" in Path(doc.plot.rendered.name,"out.svg").read_text("utf8")
    doc.graph_panel.undo.click()
    settle(doc)
    assert not doc.graph_panel.fine.data.get("hybrid")
    doc.graph_panel.redo.click()
    settle(doc)
    assert "Vector title" in Path(doc.plot.rendered.name,"out.svg").read_text("utf8")
    saved = doc.data()
    doc.populate(saved)
    doc.tabs.setCurrentWidget(doc.pages[data["objects"][2]["id"]])
    settle(doc)
    assert "Vector title" in Path(doc.plot.rendered.name,"out.svg").read_text("utf8")
    for sub in ("native","page"):
        editor = VectorEditor(host,import_layer(root/sub))
        assert len(editor.items)>30
        assert editor.preview.svg.isValid()
        editor.close()
    print("PASS native import, inner text, undo/redo, reload and Layout",flush=True)


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError):
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.show()
        try:
            check(host,Path(sys.argv[1]).resolve())
        finally:
            host.active.dirty = False
            host.close()
