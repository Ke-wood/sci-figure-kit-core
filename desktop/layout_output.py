"""Assemble freshly rendered local panels without rasterizing PDF or SVG."""
from pathlib import Path

from xml.etree import ElementTree as ET
from defusedxml.ElementTree import parse
from PySide6.QtGui import QImage,QPainter,QColor
from PySide6.QtCore import QRectF
from page_style import panel_height
from publication_spec import pixel_size

from note_paint import overlay as draw_notes

PT = 72/25.4
SVG = "http://www.w3.org/2000/svg"


def bounds(item):
    for i,p in enumerate(item["panels"]):
        margin = 6 if item["labels"] else 0
        yield i,p["x"],p["y"]+margin,p["w"],panel_height(item,p)-margin


def png(folder,item,dest):
    dpi = item["dpi"]
    width,height = pixel_size(item["width"],item["height"],dpi)
    canvas = QImage(width,height,QImage.Format.Format_RGB32)
    if canvas.isNull():
        raise ValueError("页面过大，无法创建图像")
    canvas.fill(QColor("white"))
    canvas.setDotsPerMeterX(round(dpi/.0254))
    canvas.setDotsPerMeterY(round(dpi/.0254))
    painter = QPainter(canvas)
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = dpi/25.4
        for i,x,y,w,h in bounds(item):
            part = QImage(str(folder/str(i)/"out.png"))
            if part.isNull():
                raise ValueError("无法读取分图")
            painter.drawImage(QRectF(x*s,y*s,w*s,h*s),part)
        overlay = QImage(str(folder/"labels.png"))
        if overlay.isNull():
            raise ValueError("无法读取编号层")
        painter.drawImage(canvas.rect(),overlay)
    finally:
        painter.end()
    if item.get("annotations"):
        draw_notes(folder,item,"png",canvas)
    if not canvas.save(str(dest),"PNG"):
        raise OSError("无法保存 PNG")


def pdf(folder,item,dest):
    from pypdf import PdfReader,PdfWriter,Transformation
    writer = PdfWriter()
    page = writer.add_blank_page(width=item["width"]*PT,height=item["height"]*PT)
    for i,x,y,w,h in bounds(item):
        part = PdfReader(folder/str(i)/"out.pdf").pages[0]
        transform = Transformation().scale(w*PT/float(part.mediabox.width),
                                            h*PT/float(part.mediabox.height))
        page.merge_transformed_page(part,transform.translate(x*PT,(item["height"]-y-h)*PT))
    page.merge_page(PdfReader(folder/"labels.pdf").pages[0])
    if item.get("annotations"):
        layer = PdfReader(draw_notes(folder,item,"pdf")).pages[0]
        page.merge_transformed_page(layer,Transformation().scale(item["width"]*PT/float(layer.mediabox.width),
                                                                 item["height"]*PT/float(layer.mediabox.height)))
    writer.write(str(dest))


def svg(folder,item,dest):
    ET.register_namespace("",SVG)
    ET.register_namespace("xlink","http://www.w3.org/1999/xlink")
    w,h = item["width"],item["height"]
    root = ET.Element("{"+SVG+"}svg",width=f"{w}mm",height=f"{h}mm",viewBox=f"0 0 {w} {h}")
    layers = [(folder/str(i)/"out.svg",x,y,pw,ph) for i,x,y,pw,ph in bounds(item)]
    layers.append((folder/"labels.svg",0,0,w,h))
    if item.get("annotations"):
        layers.append((draw_notes(folder,item,"svg"),0,0,w,h))
    for i,(file,x,y,pw,ph) in enumerate(layers):
        child = parse(file).getroot()
        prefix = f"L{i}_"
        for node in child.iter():
            for key,value in list(node.attrib.items()):
                if key=="id":
                    node.set(key,prefix+value)
                elif key.endswith("href") and value.startswith("#"):
                    node.set(key,"#"+prefix+value[1:])
                elif "url(#" in value:
                    node.set(key,value.replace("url(#","url(#"+prefix))
        child.attrib.update(x=str(x),y=str(y),width=str(pw),height=str(ph),overflow="hidden")
        root.append(child)
    ET.ElementTree(root).write(dest,encoding="utf-8",xml_declaration=True)


def compose(folder,item,ext):
    dest = Path(folder)/("page."+ext)
    {"png":png,"pdf":pdf,"svg":svg}[ext](Path(folder),item,dest)
    return dest
