"""Build a paired visual regression atlas from a single synthetic data fixture."""
from pathlib import Path
import json
import re
import sys
import numpy as np
from PIL import Image
from graph_worker import render
from composition import default_group,split
from graph_style import defaults


def fixture():
    return [[n,[v+d for v in [5,6,7,7,7,8,8,10,11,12]],8.1+d,2.2]
            for n,d in zip(("Control","Low","High"),(0,3,6))]


def create(dest):
    dest.mkdir(exist_ok=True)
    groups = fixture()
    for group in groups:
        group[2:] = [float(np.mean(group[1])),float(np.std(group[1],ddof=1))]
    records = []
    for width,height in ((89,77),(183,108)):
        for idx,profile in enumerate(("", "nature","science","cell")):
            name = str(width)+"-"+(profile or "baseline")
            folder = dest/name
            folder.mkdir(exist_ok=True)
            data = dict(chart="raincloud" if profile else "dot",groups=groups,error="SD",points=True)
            style = defaults({})
            fine = style["fine"] = dict(publication=dict(width_mm=width,height_mm=height,dpi=300))
            if profile:
                fine.update(press=dict(profile=profile,legend="auto",smart=True),
                            composition=dict(groups={n:split(default_group(n),idx!=2) for n,*_ in groups}))
            for k,v in (("description",data),("appearance",style)):
                (folder/(k+".json")).write_text(json.dumps(v,indent=2),"utf8")
            warning = render(folder,style,preview=lambda:True)
            pdf = (folder/"out.pdf").read_bytes()
            media = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)",pdf)
            assert media and b"/FontFile2" in pdf
            assert max(abs(float(x)*25.4/72-y) for x,y in zip(media.groups(),(width,height)))<.05
            assert "<text" in (folder/"out.svg").read_text("utf8")
            hits = json.loads((folder/"hits.json").read_text("utf8"))
            assert sum(t[0]=="point" for t in hits)==30 and sum(t[0]=="error" for t in hits)==3
            with Image.open(folder/"out.png") as im:
                assert abs(im.width-width*300/25.4)<=1 and abs(im.height-height*300/25.4)<=1
                im = im.convert("RGB")
                im.thumbnail((880,520))
                im.save(folder/"color.png")
                im.convert("L").save(folder/"gray.png")
                # Red/green channel collapse for visual inspection, not a clinical simulation.
                rgb = np.asarray(im,dtype=float)
                rgb[:,:,:2] = rgb[:,:,:2].mean(axis=2,keepdims=True)
                Image.fromarray(rgb.astype("uint8")).save(folder/"rg.png")
            issues = json.loads((folder/"proof.json").read_text("utf8"))
            records.append(dict(name=name,warning=warning,issues=issues))
    (dest/"checks.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),"utf8")
    html = """<!doctype html><meta charset=utf-8><title>Figure Studio · 出版校样</title>
    <style>body{font:16px system-ui;background:#edf2f5;margin:3vw;color:#153345}article{background:white;padding:1em;margin:1em 0}img{width:32%;vertical-align:middle}a{color:#006561;margin-right:2em}</style>
    <h1>Figure Studio · 同一组合成数据</h1><p>从左到右为彩色、灰度、红绿通道合并检查。后者仅用于排查颜色依赖。所有分组显示原始值与 Mean ± SD。</p>"""
    for record in records:
        n = record["name"]
        html += "<article><h2>"+n+" mm</h2>"+"".join(f'<img alt="{x}" src="{n}/{x}.png">' for x in ("color","gray","rg"))
        html += "<p>"+"".join(f'<a href="{n}/out.{x}">{x.upper()}</a>' for x in ("pdf","svg","png"))+"</p></article>"
    (dest/"index.html").write_text(html,"utf8")
    print(records)


if __name__=="__main__":
    create(Path(sys.argv[1]))
