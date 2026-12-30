"""Render editable SVG as Matplotlib vectors. Build viewport at the output DPI."""
import math

from matplotlib.artist import Artist
from matplotlib.colors import to_rgba
from matplotlib.patches import PathPatch
from matplotlib.text import Text
from matplotlib.transforms import Affine2D,Bbox
from svg_geometry import geometry
from svg_model import parse,viewbox,transforms,numbers,scalar,need,PAINT


def transform(s):
    result = Affine2D()
    for key,a in transforms(s):
        t = Affine2D()
        if key=="matrix":
            t = Affine2D.from_values(*a)
        elif key=="translate":
            t.translate(a[0],a[1] if len(a)>1 else 0)
        elif key=="rotate":
            t.rotate_deg_around(*(a[1:] or [0,0]),a[0])
        elif key=="scale":
            t.scale(*a)
        elif key=="skewX":
            t.skew_deg(a[0],0)
        else:
            t.skew_deg(0,a[0])
        result = t+result
    return result


def color(value,alpha):
    if value=="none":
        return "none"
    if value.startswith("rgb("):
        rgb = value[4:-1].replace(","," ").split()
        need(len(rgb)==3)
        value = tuple(float(s[:-1])/100 if s.endswith("%") else float(s)/255 for s in rgb)
    r,g,b,a = to_rgba(value)
    return r,g,b,a*alpha


class VectorLayer(Artist):
    def __init__(self,layer,slot):
        super().__init__()
        self.layer = layer
        self.root = parse(layer["svg"])
        self.ids = {n.get("id"):n for n in self.root.iter()}
        self.prefix = f"sfk-layer-{slot}-"
        self.set_zorder(layer.get("z",20))
        self.set_in_layout(False)
        self.paths = {}

    def draw(self,renderer):
        if not self.get_visible():
            return
        layer = self.layer
        ax = self.axes
        pos = ax.transAxes if layer.get("space")=="axes" else ax.transData
        x1,x2,y1,y2 = layer["extent"]
        box = Bbox.from_extents(*pos.transform((x1,y1)),*pos.transform((x2,y2)))
        x,y,w,h = viewbox(self.root)
        scale = min(abs(box.width)/w,abs(box.height)/h)
        need(0<scale<1e7,"SVG 图层范围无效")
        base = Affine2D().translate(-x-w/2,-y-h/2).scale(scale,-scale).translate(
            (box.x0+box.x1)/2,(box.y0+box.y1)/2)
        px = renderer.points_to_pixels(1)
        viewport = Bbox.intersection(ax.bbox,base.transform_bbox(Bbox.from_bounds(x,y,w,h)))
        if viewport is None:
            return
        def visit(n,parent,style,alpha,clip):
            tag = n.tag
            if tag in ("defs","clipPath") or n.get("display")=="none":
                return
            t = transform(n.get("transform",""))+parent
            a = n.attrib
            alpha *= scalar(a.get("opacity",1))
            props = dict(style)
            props.update({k:v for k,v in a.items() if k in PAINT})
            if "clip-path" in a:
                rect = self.ids[a["clip-path"][5:-1]][0]
                clip = Bbox.intersection(clip,geometry("rect",rect.attrib).get_extents(t))
                if clip is None:
                    return
            gid = self.prefix+n.get("id")
            if tag in ("svg","g"):
                renderer.open_group("g",gid)
                for child in n:
                    visit(child,t,props,alpha,clip)
                renderer.close_group("g")
                return
            if props.get("visibility")=="hidden":
                return
            if tag=="use":
                shape = self.ids[a["href"][1:]]
                t = transform(shape.get("transform",""))+Affine2D().translate(scalar(a.get("x",0)),scalar(a.get("y",0)))+t
                a,tag = shape.attrib,shape.tag
                for k in PAINT:
                    if k in a and k not in n.attrib:
                        props[k] = a[k]
                alpha *= scalar(a.get("opacity",1))
            t = t.get_affine()
            aa,bb,cc,dd,tx,ty = t.to_values()
            unit = math.sqrt(abs(aa*dd-bb*cc))/px
            need(all(math.isfinite(v) and abs(v)<1e9 for v in (aa,bb,cc,dd,tx,ty)) and unit<=1e6)
            if not unit:
                return
            fill = color(props.get("fill","black"),alpha*scalar(props.get("fill-opacity",1)))
            stroke = color(props.get("stroke","none"),alpha*scalar(props.get("stroke-opacity",1)))
            if tag=="text":
                size = scalar(props.get("font-size",16))*math.hypot(cc,dd)/px
                if size<=0 or fill=="none":
                    return
                need(size<4096,"SVG 字号过大")
                family = [f.strip(" '" + chr(34)) for f in props.get("font-family","sans-serif").split(",")]
                artist = Text(scalar(a.get("x",0)),scalar(a.get("y",0)),n.text or "",color=fill,
                              fontsize=size,fontfamily=family,fontstyle=props.get("font-style","normal"),
                              fontweight=props.get("font-weight","normal"),parse_math=False,
                              ha={"start":"left","middle":"center","end":"right"}[props.get("text-anchor","start")],
                              va="baseline",rotation=math.degrees(math.atan2(bb,aa)),rotation_mode="anchor")
            else:
                key = a["id"]
                if key not in self.paths:
                    self.paths[key] = geometry(tag,a)
                dash = props.get("stroke-dasharray","none")
                width = scalar(props.get("stroke-width",1))*unit
                need(width<=10000)
                artist = PathPatch(self.paths[key],facecolor="none" if tag=="line" else fill,edgecolor=stroke,
                    linewidth=width,capstyle={"square":"projecting"}.get(props.get("stroke-linecap"),props.get("stroke-linecap","butt")),
                    joinstyle=props.get("stroke-linejoin","miter"))
                if dash!="none" and width:
                    from matplotlib import rcParams
                    ratio = unit/width if rcParams["lines.scale_dashes"] else unit
                    dashes = numbers(dash)
                    need(dashes and min(dashes)>=0 and max(dashes)>0)
                    artist.set_linestyle((scalar(props.get("stroke-dashoffset",0))*ratio,[v*ratio for v in dashes]))
            artist.set_figure(self.figure)
            artist.set_transform(t)
            artist.set_gid(gid)
            artist.set_clip_box(clip)
            artist.set_clip_on(True)
            artist.draw(renderer)
        visit(self.root,base,{},layer.get("alpha",1),viewport)
