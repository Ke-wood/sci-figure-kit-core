"""Portable data-only layers. Projects cannot select executables, URLs or modules."""
import base64
import io
import math
import re
import struct

TYPES = ("line","points","band","text","svg","image")


def validate(layers):
    def require(ok):
        if not ok:
            raise ValueError("Invalid hybrid layer")
    def number(x):
        return type(x) in (float,int) and abs(x)<=1e100 and math.isfinite(x)
    require(isinstance(layers,list) and len(layers)<=128)
    for layer in layers:
        require(isinstance(layer,dict))
        kind = layer.get("kind")
        require(kind in TYPES)
        fields = {"kind","axis","space","z","alpha","color","size","visible","name"}
        required = {"line":{"x","y"},"points":{"x","y"},"band":{"x","y","upper"},
                    "text":{"x","y","text"},"image":{"extent","png"},"svg":{"extent","svg"}}[kind]
        require(required<=layer.keys()<=fields|required)
        require(type(layer.get("axis",0))==int and 0<=layer.get("axis",0)<32)
        require(layer.get("space","data") in ("data","axes"))
        require(type(layer.get("visible",True))==bool and isinstance(layer.get("name",""),str))
        require(re.fullmatch("#[a-fA-F0-9]{6}",str(layer.get("color","#204862"))))
        for key,a,b in (("z",-1000,1000),("alpha",0,1),("size",.01,1000)):
            v = layer.get(key,1)
            require(number(v) and a<=v<=b)
        if kind=="text":
            require(number(layer["x"]) and number(layer["y"]) and isinstance(layer["text"],str)
                    and 0<len(layer["text"])<=1000)
        elif kind in ("svg","image"):
            e = layer["extent"]
            require(isinstance(e,list) and len(e)==4 and all(map(number,e)) and e[0]<e[1] and e[2]<e[3])
            if kind=="svg":
                from svg_model import checked
                require(isinstance(layer["svg"],str))
                checked(layer["svg"])
                continue
            require(isinstance(layer["png"],str) and len(layer["png"])<12000000)
            raw = base64.b64decode(layer["png"],validate=True)
            require(len(raw)>32 and raw.startswith(b"\x89PNG\r\n\x1a\n") and raw[12:16]==b"IHDR")
            w,h = struct.unpack(">II",raw[16:24])
            require(0<w*h<=16000000)
        else:
            for k in required:
                require(isinstance(layer[k],list) and 0<len(layer[k])<=100000
                        and len(layer[k])==len(layer["x"]) and all(map(number,layer[k])))
            if kind=="band":
                require(all(a<=b for a,b in zip(layer["y"],layer["upper"])))


def paint(fig,layers):
    validate(layers)
    fig.overlay_handles = []
    for slot,layer in enumerate(layers):
        if not layer.get("visible",True):
            continue
        index = layer.get("axis",0)
        if index>=len(fig.axes):
            raise ValueError("自定义层目标轴不存在")
        ax = fig.axes[index]
        kind = layer["kind"]
        axes = layer.get("space","data")=="axes"
        kw = dict(transform=ax.transAxes if axes else ax.transData,
                  zorder=layer.get("z",20),alpha=layer.get("alpha",1))
        x,y = layer.get("x"),layer.get("y")
        color = layer.get("color","#204862")
        # Overlays must not move a fitted axis or alter a saved statistical result.
        limits = ax.get_xlim(),ax.get_ylim()
        if kind in ("svg","image"):
            fig.overlay_handles.append((slot,layer,kw["transform"]))
        if kind=="text":
            ax.text(x,y,layer["text"],fontsize=layer.get("size",9),color=color,parse_math=False,**kw)
        elif kind=="points":
            ax.scatter(x,y,s=layer.get("size",16),color=color,**kw).custom_overlay = True
        elif kind=="line":
            ax.plot(x,y,lw=layer.get("size",1),color=color,**kw)
        elif kind=="band":
            ax.fill_between(x,y,layer["upper"],color=color,**kw)
        elif kind=="svg":
            from svg_paint import VectorLayer
            ax.add_artist(VectorLayer(layer,slot))
        else:
            from matplotlib.image import imread,AxesImage
            data = imread(io.BytesIO(base64.b64decode(layer["png"])),format="png")
            overlay = AxesImage(ax,extent=layer["extent"],origin="upper",**kw)
            overlay.set_data(data)
            ax.add_image(overlay)
        ax.set_xlim(limits[0])
        ax.set_ylim(limits[1])


def image_layer(png,extent=(0,1,0,1),**options):
    """Embed a transparent custom Python/R render without executable project content."""
    spec = dict(kind="image",extent=list(extent),png=base64.b64encode(png).decode("ascii"))
    spec.update(space="axes")
    spec.update(options)
    validate([spec])
    return spec


def capture(renderer,fig,source,audit):
    from copy import deepcopy
    from types import MappingProxyType
    import json
    axes = [dict(xlim=list(ax.get_xlim()),ylim=list(ax.get_ylim())) for ax in fig.axes]
    ctx = MappingProxyType(dict(api="sci-figure/renderer/1",source=deepcopy(source),
                                result=deepcopy(audit),axes=axes,dimensions=list(fig.get_size_inches())))
    extra = list(renderer(ctx))
    validate(extra)
    return json.loads(json.dumps(extra,allow_nan=False))


def svg_layer(svg,extent=(0,1,0,1),**options):
    from svg_model import parse,serialize
    spec = dict(space="axes",extent=list(extent))
    spec.update(options)
    spec.update(kind="svg",svg=serialize(parse(svg)))
    validate([spec])
    return spec


def import_layer(source,extent=(0,1,0,1),**options):
    """Prefer vector output when given an export folder. Never silently rasterize."""
    from pathlib import Path
    path = Path(source)
    if path.is_dir():
        path = next((path/(stem+"."+ext) for ext in ("svg","png") for stem in ("out","figure","page")
                     if (path/(stem+"."+ext)).is_file()),path)
    suffix = path.suffix.lower()
    if suffix not in (".svg",".png") or not path.is_file() or path.stat().st_size>(4000000 if suffix==".svg" else 8900000):
        raise ValueError("请选择 SVG（最多 4 MB）或 PNG（最多 8.9 MB）")
    options.setdefault("name",path.name)
    return (svg_layer if suffix==".svg" else image_layer)(path.read_bytes(),extent,**options)
