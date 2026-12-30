"""Synthetic publication project. Verify actual preview pixels and unchanged linked sources."""
from copy import deepcopy
from time import monotonic
from PySide6.QtTest import QTest
from check_styles import QApplication,Qt,Studio,TemporaryDirectory,patch,read_project,Path,sys
from batch_edit import stage
from batch_ui import Compare


def run(w,folder,dest):
    data,_ = read_project(folder)
    doc = w.active
    doc.populate(data)
    objects = list(doc.book.items.values())
    graphs = [o for o in objects if o["kind"]=="graph"]
    page = next(o for o in objects if o["kind"]=="layout")
    doc.tabs.setCurrentWidget(doc.pages[graphs[0]["id"]])
    before = deepcopy(doc.book.items)
    p = page["panels"][1]
    steps = [dict(target=graphs[0]["id"],command=dict(op="graph",style=dict(title="Exposure",grid=False))),
             dict(target=graphs[1]["id"],command=dict(op="graph",edits=[dict(layer=0,ids=["caption"],
                  changes=dict(text="Study cohort",fill="#784A75"))])),
             dict(target=page["id"],command=dict(op="layout",panels=[dict(index=1,w=p["w"]-6,x=p["x"]+3)]))]
    plan = stage(doc,dict(op="batch",steps=steps))
    view = Compare(w,doc,plan)
    view.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    view.show()
    try:
        for i in range(3):
            view.menu.setCurrentIndex(i)
            until = monotonic()+100
            while view.proc and monotonic()<until:
                QTest.qWait(30)
            assert view.ok.isEnabled(),view.status.text()
            a,b = (label.pixmap().toImage() for label in view.images)
            assert a!=b
            assert doc.book.items==before
            assert view.grab().save(str(dest/f"compare-{i}.png"))
            print("PASS pair",i,flush=True)
    finally:
        view.reject()
    doc.chat.journal.apply(doc,plan,"test")
    after = deepcopy(doc.book.items)
    assert all(before[o["id"]]==after[o["id"]] for o in objects if o["kind"] in ("analysis","table"))
    doc.chat.journal.travel(doc,"test")
    assert doc.book.items==before
    doc.chat.journal.travel(doc,"test",True)
    assert doc.book.items==after
    from projects import write_project
    path = dest/"project"
    path.mkdir()
    write_project(path,doc.data(),None)
    assert read_project(path)[0]["objects"]==doc.data()["objects"]
    print("PASS history and reload",flush=True)


if __name__=="__main__":
    app = QApplication([])
    dest = Path(sys.argv[2]).resolve()
    dest.mkdir()
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        try:
            run(w,Path(sys.argv[1]).resolve(),dest)
        finally:
            w.active.dirty = False
            w.close()
