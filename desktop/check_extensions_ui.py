"""Reopen cross-Mod projects without the extension registry and edit native titles."""
from check_styles import QApplication,Qt,Studio,TemporaryDirectory,patch,read_project,settle,Path,sys

if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError), \
            patch("extensions.discover",side_effect=AssertionError):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        doc = w.active
        for folder in sys.argv[1:]:
            data,_ = read_project(Path(folder))
            doc.populate(data)
            table,analysis,graph = data["objects"]
            doc.tabs.setCurrentWidget(doc.pages[graph["id"]])
            settle(doc)
            doc.graph_panel.title.setText("Native title")
            settle(doc)
            assert "Native title" in Path(doc.plot.rendered.name,"out.svg").read_text("utf8")
            assert doc.book.items[graph["id"]].get("extensions")==graph.get("extensions")
            if "plan" in analysis:
                assert doc.results.snapshot==analysis["snapshot"]
            doc.dirty = False
            print("PASS",folder,flush=True)
        w.close()
