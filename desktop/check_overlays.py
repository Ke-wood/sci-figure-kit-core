"""Exercise real inspector, page gestures, archive and three publication formats."""
from check_layout import example,wait,Studio,QApplication,Qt,TemporaryDirectory,write_project,read_project,Path,patch,sys,PdfReader,QImage,parse,pixel_size
from PySide6.QtTest import QTest
from PySide6.QtCore import QPointF
from layout_presets import apply_preset


def run(w,path,dest):
    doc = w.active
    data = example(path)
    doc.populate(data)
    page = doc.pages[data["objects"][-1]["id"]]
    doc.tabs.setCurrentWidget(page)
    w.show()
    QApplication.processEvents()
    tools = doc.layout_tools
    tools.selector.setCurrentIndex(4)
    page.change(**apply_preset(page.item,"hero"))
    assert page.item["width"]==180
    page.travel()
    assert page.item["width"]==210
    page.travel(True)
    H = page.item["height"]
    page.change(height=H+22)
    tools.selector.setCurrentIndex(5)
    def place(kind,x,y,end=None):
        tools.note_kind.setCurrentIndex(tools.note_kind.findData(kind))
        tools.props["text"].setText("Group comparisons" if kind=="text" else "mm")
        tools.props["rate"].setValue(1)
        tools.props["length"].setValue(10)
        page.notes.arm()
        QApplication.processEvents()
        f,s = page.frame()
        def pt(a,b):
            return (f.topLeft()+QPointF(a*s,b*s)).toPoint()
        left = Qt.MouseButton.LeftButton
        QTest.mousePress(page,left,pos=pt(x,y))
        QTest.mouseRelease(page,left,pos=pt(*(end or (x,y))))
        assert page.item["annotations"][-1]["kind"]==kind,tools.info.text()
    place("text",6,H+4)
    place("arrow",50,H+7,(66,H+7))
    place("line",6,H+11,(67,H+11))
    place("box",73,H+3,(91,H+12))
    place("scale",150,H+10)
    place("inset",95,119,(104,125))
    tools.note_kind.setCurrentIndex(tools.note_kind.findData("inset"))
    notes = page.item["annotations"].copy()
    notes[-1] = dict(notes[-1],x=.56,y=(H+2)/(H+22))
    page.change(annotations=notes)
    page.travel()
    page.travel(True)
    assert page.item["annotations"]==notes
    data["objects"][-1] = page.item
    write_project(dest/"project",data,None)
    assert read_project(dest/"project")[0]["objects"][-1]==page.item
    wait(page.job)
    assert len(page.job.images)==3
    issues = page.job.checks()
    assert any("有效分辨率" in h for h in issues)
    assert any("校准" in h for h in issues)
    assert not any("未识别到有效误差" in h or "图内说明" in h for h in issues),issues
    w.grab().scaledToWidth(1320,Qt.TransformationMode.SmoothTransformation).save(str(dest/"preview.png"))
    for ext in ("pdf","svg","png"):
        path = dest/("Layout."+ext)
        page.job.start(path)
        wait(page.job)
        assert page.job.message.startswith("已导出")
        if ext=="pdf":
            p = PdfReader(path).pages[0]
            assert "Group comparisons" in p.extract_text().replace("\t"," ")
        elif ext=="svg":
            root = parse(path).getroot()
            assert "Group comparisons" in "".join(root.itertext())
            assert any(n.tag.endswith("}image") for n in root.iter())
        else:
            im = QImage(str(path))
            assert (im.width(),im.height())==pixel_size(180,H+22,300)
            assert any(im.pixelColor(x,y).lightness()<180 for x in range(70,500,2)
                       for y in range(round((H+3)*300/25.4),round((H+10)*300/25.4),2))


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
