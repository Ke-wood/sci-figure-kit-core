from publication_spec import validate_publication,pixel_size
import math


def new_layout():
    return dict(width=180.,height=150.,dpi=300,labels=True,panels=[],uniform={})


def validate_layout(item,ids):
    pixel_size(item["width"],item["height"],item["dpi"])
    uniform = item["uniform"]
    if not isinstance(uniform,dict) or set(uniform)-{"font_pt","stroke_pt","family"}:
        raise ValueError("版面统一样式无效")
    validate_publication(uniform)
    if type(item["labels"]) is not bool or not isinstance(item["panels"],list) or len(item["panels"])>24:
        raise ValueError("每页最多 24 张分图")
    for p in item["panels"]:
        if (not isinstance(p,dict) or set(p)!={"graph","x","y","w","h"} or
                not isinstance(p["graph"],str) or ids.get(p["graph"])!="graph"):
            raise ValueError("分图来源无效")
        if any(type(p[k]) not in (int,float) or not 0<=p[k]<=360 for k in ("x","y","w","h")):
            raise ValueError("分图位置或尺寸无效")
        if (p["w"]<30 or p["h"]<25 or p["x"]+p["w"]>item["width"]+1e-7 or
                p["y"]+p["h"]>item["height"]+1e-7):
            raise ValueError("分图需在页内且不小于 30 × 25 mm")


def grid_panels(item,columns):
    panels = item["panels"]
    if not panels:
        return []
    rows = math.ceil(len(panels)/columns)
    w = (item["width"]-4)/columns-4
    h = (item["height"]-4)/rows-4
    if w<30 or h<25:
        raise ValueError("版面过小，请调整列数或扩大页面")
    return [dict(p,x=4+(i%columns)*(w+4),y=4+(i//columns)*(h+4),w=w,h=h)
            for i,p in enumerate(panels)]


def add_panel(item,graph,x=None,y=None):
    panels = item["panels"]
    w,h = max(30,item["width"]/2-6),max(25,item["height"]/2-6)
    if x is None:
        for i in range(4):
            x = min(item["width"]-w,4+i%2*(w+4))
            y = min(item["height"]-h,4+i//2*(h+4))
            if all(x+w<=p["x"] or y+h<=p["y"] or x>=p["x"]+p["w"] or y>=p["y"]+p["h"] for p in panels):
                break
        else:
            raise ValueError("无空位，请缩小分图或拖到指定位置")
    else:
        x = max(0,min(x-w/2,item["width"]-w))
        y = max(0,min(y-h/2,item["height"]-h))
    return [*panels,dict(graph=graph,x=x,y=y,w=w,h=h)]
