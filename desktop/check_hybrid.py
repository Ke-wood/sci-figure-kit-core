"""Verify SDK projects in the real editor, including undo and no statistical rerun."""
from check_canvas import QApplication,Studio,TemporaryDirectory,patch,read_project,settle,Path,sys,Qt
from PySide6.QtWidgets import QDialog,QCheckBox


def check(doc,folder):
    data,_ = read_project(folder)
    doc.populate(data)
    table,analysis,graph = data["objects"]
    doc.tabs.setCurrentWidget(doc.pages[graph["id"]])
    settle(doc)
    if "plan" in analysis:
        assert doc.results.snapshot==analysis["snapshot"]
    panel = doc.graph_panel
    assert not panel.hybrid.isHidden()
    def accept(dialog):
        dialog.findChild(QCheckBox).setChecked(False)
        return 1
    with patch.object(QDialog,"exec",accept):
        panel.hybrid.click()
    settle(doc)
    assert not panel.fine.data["hybrid"][0]["visible"]
    panel.undo.click()
    settle(doc)
    assert panel.fine.data["hybrid"][0].get("visible",True)
    panel.title.setText("Edited natively")
    settle(doc)
    svg = Path(doc.plot.rendered.name,"out.svg").read_text("utf8")
    assert "Edited natively" in svg and "Reference" in svg
    print("OK",folder,flush=True)
    doc.dirty = False


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        try:
            w.show()
            for folder in sys.argv[1:]:
                check(w.active,Path(folder))
        finally:
            w.active.dirty=False
            w.close()
