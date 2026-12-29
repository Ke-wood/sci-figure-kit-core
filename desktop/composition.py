"""Portable, per-graph configuration for independent layers and categorical series."""
import math

LAYERS = ("bar","density","box","points","center","error")
MODES = ("dodge","overlay","stack")
POINTS = ("jitter","swarm","strip","center","right","left")


def validate(cfg):
    def require(ok):
        if not ok:
            raise ValueError("无效的系列、图层或坐标设置")

    def number(x,low,high):
        return type(x) in (int,float) and low<=x<=high and math.isfinite(x)

    def label(s):
        return isinstance(s,str) and len(s)<=100 and s.isprintable()

    require(isinstance(cfg,dict) and set(cfg)<={"groups","mode","gap","detail","low","high","right","corner"})
    require(cfg.get("mode","dodge") in MODES and number(cfg.get("gap",1),.5,3))
    require(label(cfg.get("right","")) and cfg.get("corner",0) in range(4))
    detail = cfg.get("detail","none")
    require(detail in ("none","break","inset"))
    if detail!="none":
        require(all(number(cfg.get(k),-1e100,1e100) for k in ("low","high")) and cfg["low"]<cfg["high"])
    groups = cfg.get("groups")
    require(isinstance(groups,dict) and 1<=len(groups)<=12)
    keys = set()
    sides = set()
    for name,g in groups.items():
        require(isinstance(name,str) and bool(name) and isinstance(g,dict))
        require(set(g)=={"category","series","side","points","layers"})
        require(label(g["category"]) and g["category"].strip() and label(g["series"]))
        key = (g["category"],g["series"])
        require(key not in keys)
        keys.add(key)
        require(g["side"] in ("left","right") and g["points"] in POINTS)
        sides.add(g["side"])
        specs = g["layers"]
        require(isinstance(specs,dict) and set(specs)==set(LAYERS))
        for spec in specs.values():
            require(isinstance(spec,list) and len(spec)==3 and number(spec[0],.05,2)
                    and number(spec[1],-1,1) and type(spec[2])==int and 1<=spec[2]<=30)
    if "right" in sides:
        require("left" in sides and cfg.get("right","").strip() and detail=="none" and cfg.get("mode")!="stack")


def split(g,right=True):
    sign = 1 if right else -1
    g["points"] = "right" if right else "left"
    for key,(width,offset) in {"density":(.78,-.12),"box":(.4,-.015),"points":(.81,.20),
                               "center":(.72,.101),"error":(.42,.101)}.items():
        g["layers"][key][:2] = [width,offset*sign]
    return g


def default_group(name):
    return dict(category=name,series="",side="left",points="jitter",
                layers={k:[1,0,i+1] for i,k in enumerate(LAYERS)})
