"""Native end-to-end check for publication pages with multiple sources."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch
import sys
from uuid import uuid4
from defusedxml.ElementTree import parse
from pypdf import PdfReader
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from studio import Studio
from projects import read_project,write_project
from publication_spec import pixel_size
from layout_model import new_layout


def example(path):
    data,_ = read_project(path)
    source = data["objects"]
    graphs = [source[i] for i in (2,11,16)]
    data["objects"] = [source[i] for i in (0,1,2,9,10,11,14,15,16)]
    layout = dict(new_layout(),name="Figure 1",id=str(uuid4()),kind="layout",width=210,height=177,
                  uniform=dict(family="Arial",font_pt=7,stroke_pt=.8))
    for obj,box in zip(graphs,[(5,4,200,82),(5,90,98,83),(107,90,98,83)]):
        x,y,w,h = box
        layout["panels"].append(dict(graph=obj["id"],x=x,y=y,w=w,h=h))
    data["objects"].append(layout)
    return data


def wait(job):
    deadline = monotonic()+120
    while job.proc or job.delay.isActive():
        QApplication.processEvents()
        if monotonic()>deadline:
            raise AssertionError("Layout timeout")
    print(job.message,flush=True)


def run(w,path,dest):
    data = example(path)
    folder = dest/"project"
    if not folder.exists():
        write_project(folder,data,None)
    data,_ = read_project(folder)
    doc = w.active
    doc.populate(data)
    uid = data["objects"][-1]["id"]
    page = doc.pages[uid]
    doc.tabs.setCurrentWidget(page)
    w.show()
    QApplication.processEvents()
    wait(page.job)
    assert len(page.job.images)==3
    sources = [p["graph"] for p in page.item["panels"]]
    assert all("appearance" not in doc.book.items[k] for k in sources)
    w.grab().scaledToWidth(1320,Qt.TransformationMode.SmoothTransformation).save(str(dest/"layout.png"))
    for ext in ("pdf","svg","png"):
        out = dest/("Figure-1."+ext)
        page.job.start(out)
        wait(page.job)
        assert out.exists() and page.job.message.startswith("已导出")
        if ext=="pdf":
            pdf = PdfReader(out)
            assert len(pdf.pages)==1
            p = pdf.pages[0]
            assert abs(float(p.mediabox.width)*25.4/72-210)<.001
            assert abs(float(p.mediabox.height)*25.4/72-177)<.001
            assert "/Font" in p["/Resources"] and len(p.get_contents().get_data())>10000
        elif ext=="svg":
            tree = parse(out)
            ids = [n.get("id") for n in tree.iter() if n.get("id")]
            assert len(ids)==len(set(ids))
            assert all(any(t.text==letter for t in tree.iter()) for letter in "ABC")
            assert "Arial" in out.read_text("utf8")
        else:
            img = QImage(str(out))
            assert (img.width(),img.height())==pixel_size(210,177,300)
    doc.table.item(0,1).setText("200")
    missing = dest/"stale.pdf"
    page.job.start(missing)
    assert not missing.exists() and "重新分析" in page.job.message
    assert not page.job.images
    print("OK: linked panels, original style intact, single page, vectors, PNG, stale source blocked")


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1560,1060)
        try:
            dest = Path(sys.argv[2]) if len(sys.argv)>2 else Path(tmp)
            dest.mkdir(exist_ok=True)
            run(w,Path(sys.argv[1]),dest)
        finally:
            w.active.dirty = False
            w.close()
