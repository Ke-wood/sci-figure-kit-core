"""Exercise scoped axis groups through the actual preview/export processes."""
from check_layout import QApplication,Studio,patch,Path,TemporaryDirectory,Qt,read_project,write_project,wait
from page_axes import assign
from copy import deepcopy
import sys


def check(w,path,folder,axis):
    doc = w.active
    doc.populate(read_project(path)[0])
    uid = next(k for k,v in doc.book.items.items() if v["kind"]=="layout")
    page = doc.pages[uid]
    doc.tabs.setCurrentWidget(page)
    w.show()
    QApplication.processEvents()
    ids = [p["graph"] for p in page.item["panels"]]
    graphs = deepcopy([doc.book.items[k] for k in ids])
    if axis=="x":
        selected = [k for k in ids if doc.book.items[k].get("appearance",{}).get("view") in ("model_roc","calibration")]
        spec = dict(min=0,max=1,step=.2)
    else:
        selected = ids[:2]
        spec = dict(min=0,max=30,step=5)
    assert len(selected)==2
    old = page.item["uniform"]
    page.change(uniform=assign(page.item,selected,axis,spec))
    page.travel()
    assert page.item["uniform"]==old
    page.travel(True)
    page.selected = {ids.index(k) for k in selected}
    tools = doc.layout_tools
    tools.uniform["font_pt"].setValue(8)
    tools.local_style(False)
    folder.mkdir(exist_ok=True)
    out = folder/(axis+".pdf")
    page.job.start(out)
    wait(page.job)
    assert out.exists() and page.job.images,page.job.message
    rendered = [page.job.axes[ids.index(k)] for k in selected]
    assert rendered[0]["ticks"][axis]==rendered[1]["ticks"][axis]
    assert all(r["limits"][axis]==[0,spec["max"]] for r in rendered)
    assert graphs==[doc.book.items[k] for k in ids]
    write_project(folder/axis,doc.data(),None)
    assert read_project(folder/axis)[0]
    page.grab().save(str(folder/(axis+".png")))
    assert page.axis_boxes
    page.change(uniform=assign(page.item,selected,axis,None))
    doc.dirty = False


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError):
        for axis,name in zip("yx",sys.argv[2:]):
            w = Studio(tmp)
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            w.resize(1600,990)
            try:
                check(w,Path(name),Path(sys.argv[1]),axis)
            finally:
                w.active.dirty = False
                w.close()
