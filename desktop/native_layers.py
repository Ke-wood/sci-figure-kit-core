"""Presentation-only schema. No free numeric observations, intervals or p values."""
import re

LABELS = dict(bar="柱体",density="小提琴",box="箱体与须",points="散点",center="统计中心",error="误差线",sig="显著性标注")
LIMITS = dict(alpha=(5,100),stroke=(1,60),z=(1,100),shift=(-35,35),scale=(10,120))


def validate(cfg):
    def check(ok):
        if not ok:
            raise ValueError("原生图层样式无效")
    def style(spec,role):
        check(isinstance(spec,dict))
        for k,v in spec.items():
            if k=="ink":
                check(isinstance(v,str) and re.fullmatch("#[0-9a-fA-F]{6}",v))
            elif k=="packing" and role=="points":
                from composition import POINTS
                check(v in POINTS)
            elif k=="hidden" and role=="sig":
                check(type(v) is bool)
            else:
                check((role!="sig" or k not in ("scale","shift")) and k in LIMITS and type(v) is int and LIMITS[k][0]<=v<=LIMITS[k][1])
    check(isinstance(cfg,dict) and set(cfg)<={"groups","sig"})
    groups = cfg.get("groups",{})
    check(isinstance(groups,dict) and len(groups)<=128)
    for name,roles in groups.items():
        check(isinstance(name,str) and name and isinstance(roles,dict))
        for role,spec in roles.items():
            check(role in LABELS and role!="sig")
            style(spec,role)
            radius = {"bar":34,"density":39,"points":31,"box":16}.get(role,0)
            if abs(spec.get("shift",0))*100+spec.get("scale",100)*radius>5000:
                raise ValueError(name+" 图层超出本组，请减小宽度或横移")
    style(cfg.get("sig",{}),"sig")


def visible(flags,role):
    return "no_"+role not in flags if role in ("error","center") else role in flags


def switch(flags,role,on):
    result = set(flags)
    negative = role in ("error","center")
    key = "no_"+role if negative else role
    (result.add if on!=negative else result.discard)(key)
    if role=="density" and not on:
        result.discard("half")
    if not result-{"no_error","no_center"} and len(result)==2:
        raise ValueError("每组至少保留一个可见图层")
    return sorted(result)
