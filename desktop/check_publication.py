"""Verify finished file dimensions and typography, including basic graphs."""
from pathlib import Path
import re
import struct
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from check_styles import QApplication,Qt,Studio,read_project,settle
from publication_spec import pixel_size


def verify(doc,tmp,width,height,dpi):
    settle(doc)
    assert not doc.plot.graph_message,doc.plot.graph_message
    folder = Path(doc.plot.rendered.name)
    pdf = (folder/"out.pdf").read_bytes()
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)",pdf)
    assert box and b"/FontFile2" in pdf
    svg = (folder/"out.svg").read_text("utf8")
    root = ElementTree.fromstring(svg)
    for i,(key,mm) in enumerate((("width",width),("height",height))):
        assert abs(float(root.get(key).removesuffix("pt"))*25.4/72-mm)<.001
        assert abs(float(box.group(i+1))*25.4/72-mm)<.001
    assert "Arial" in svg and "8px" in svg and "stroke-width: 0.8" in svg
    png = (folder/"out.png").read_bytes()
    pixels = struct.unpack(">II",png[16:24])
    assert pixels==pixel_size(width,height,dpi),pixels
    offset = png.index(b"pHYs")+4
    x,y,unit = struct.unpack(">IIB",png[offset:offset+9])
    assert x==y and unit==1 and abs(x*.0254-dpi)<.02
    with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(tmp),"")):
        doc.save_figure.click()
    assert tmp.read_bytes()==pdf
    print(width,height,dpi,pixels,flush=True)


def check(w,tmp,data,capture):
    doc = w.active
    fine = doc.graph_panel.fine
    pub = fine.publication
    fine.section.setCurrentIndex(fine.section.findData(6))
    pub.size.setCurrentIndex(3)
    pub.dpi.setCurrentIndex(pub.dpi.findData(1200))
    assert not pub.submit.isEnabled()
    pub.size.setCurrentIndex(1)
    pub.dpi.setCurrentIndex(pub.dpi.findData(600))
    pub.family.setCurrentText("Arial")
    pub.fields["font_pt"].setValue(8)
    pub.fields["stroke_pt"].setValue(.8)
    pub.submit.click()
    verify(doc,tmp/"basic.pdf",85,70,600)
    doc.graph_panel.undo.click()
    assert not doc.save_figure.isVisible()
    doc.graph_panel.redo.click()
    settle(doc)
    doc.error.setCurrentText("IQR")
    settle(doc)
    assert "Median [Q1, Q3]" in (Path(doc.plot.rendered.name)/"out.svg").read_text("utf8")
    doc.graph_panel.styles.copy_button.click()
    doc.populate(data)
    doc.tabs.setCurrentWidget(doc.pages[data["objects"][2]["id"]])
    snapshot = doc.results.snapshot.copy()
    doc.graph_panel.styles.paste_button.click()
    assert pub.fields["width_mm"].value()==85
    pub.size.setCurrentIndex(3)
    pub.fields["height_mm"].setValue(110)
    pub.submit.click()
    verify(doc,tmp/"advanced.pdf",180,110,600)
    assert doc.results.snapshot==snapshot
    assert not doc.graph_panel.sizes["font"].isEnabled()
    fine.section.setCurrentIndex(fine.section.findData(6))
    if capture:
        QApplication.processEvents()
        w.grab().scaledToWidth(1300,Qt.TransformationMode.SmoothTransformation).save(capture)
    doc.graph_panel.reset()
    assert doc.graph_panel.sizes["font"].isEnabled()
    print("OK: publication settings, undo/redo, transfer, PDF media box, SVG text and PNG resolution")


if __name__=="__main__":
    app = QApplication([])
    with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        w = Studio(tmp)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1620,1160)
        w.show()
        QApplication.processEvents()
        try:
            check(w,Path(tmp),read_project(Path(sys.argv[1]))[0],sys.argv[2] if len(sys.argv)>2 else None)
        finally:
            w.active.dirty = False
            w.close()
