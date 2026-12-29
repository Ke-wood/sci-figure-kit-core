"""Qt editor, source persistence, categorical alignment and actual publication output."""
from check_canvas import QApplication,Studio,TemporaryDirectory,patch,read_project,settle,Path,sys,Qt
from projects import write_project
from composition_ui import Compose
from linked import linked_sample
from shutil import copyfile


def check(doc,dest):
    data = linked_sample()
    rows = data["objects"][0]["rows"]
    rows[:] = [[g,str(y+d)] for g,d in zip(("A1","A2","B1","B2"),(0,2,8,10))
               for y in [7,8,8,8,9,10,11,11,12,14,15]]
    doc.populate(data)
    doc.tabs.setCurrentWidget(doc.pages[data["objects"][1]["id"]])
    p = doc.graph_panel
    names = p.layers.names
    assert len(names)==4,names
    dest.mkdir(exist_ok=True)
    for mode in ("right","left","inset","break","double","stack","dodge"):
        if mode!="right":
            doc.variant.click()
        ui = Compose(p,names)
        ui.split_all(mode!="left")
        if mode in ("inset","break"):
            ui.detail.setCurrentIndex(ui.detail.findData(mode))
            ui.lo.setText("11" if mode=="inset" else "14")
            ui.hi.setText("15")
        else:
            ui.detail.setCurrentIndex(0)
        if mode=="double":
            ui.rows[3][3].setCurrentIndex(1)
            ui.right.setText("B2 (a.u.)")
        elif mode in ("stack","dodge"):
            for i,row in enumerate(ui.rows):
                row[1].setText("Region "+str(i//2+1))
                row[2].setText(("Early","Late")[i%2])
                row[3].setCurrentIndex(0)
            ui.mode.setCurrentIndex(ui.mode.findData(mode))
            if mode=="stack":
                ui.use_split = False
                p.layers.preset(p.layers.quick.findText("仅柱"))
        ui.apply()
        settle(doc)
        doc.book.change(doc.current,name="Series "+mode)
        folder = Path(doc.plot.rendered.name)
        for ext in ("png","svg","pdf"):
            copyfile(folder/("out."+ext),dest/(mode+"."+ext))
        if mode=="right":
            assert len([h for h in doc.plot.hits if h[0]=="point"])==44
            p.undo.click()
            assert "composition" not in p.fine.data
            p.redo.click()
            settle(doc)
    write_project(dest/"project",doc.data(),None)
    assert read_project(dest/"project")[0]
    print("OK seven categorical views")


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError),patch(
            "composition_ui.QMessageBox.warning",side_effect=AssertionError):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1600,1000)
        try:
            w.show()
            check(w.active,Path(sys.argv[1]))
        finally:
            w.active.dirty = False
            w.close()
