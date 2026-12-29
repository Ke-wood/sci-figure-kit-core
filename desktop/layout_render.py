"""Isolated Layout renderer. Inputs contain only frozen statistics and style data."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from graph_worker import render,plt,template
from page_style import prepare_page,panel_height,STYLE_KEYS
from press import PROFILES
from layout_model import validate_layout


def build(folder,ext):
    item = json.loads((folder/"layout.json").read_text("utf8"))
    validate_layout(item,{p["graph"]:"graph" for p in item["panels"]})
    margin = 6 if item["labels"] else 0
    notes = []
    styles,colors = prepare_page(folder,item)
    cfg = item["uniform"]
    jobs = []
    for i,p in enumerate(item["panels"]):
        root = folder/str(i)
        style = styles[i]
        fine = style.setdefault("fine",{})
        original = fine.get("publication",{})
        spec = {key:original[key] for key in ("family","font_pt","stroke_pt") if key in original}
        style["theme"] = item["uniform"].get("theme",style["theme"])
        if cfg.get("profile"):
            spec = {}
        spec.update({k:v for k,v in cfg.items() if k in STYLE_KEYS})
        local = cfg.get("panel_styles",{}).get(p["graph"],{})
        spec.update({k:v for k,v in local.items() if k in STYLE_KEYS})
        style["theme"] = local.get("theme",style["theme"])
        spec["dpi"] = item["dpi"] if ext else 150
        fine["publication"] = spec
        crop = any(n.get("graph")==p["graph"] for n in item.get("annotations",[]))
        jobs.append(dict(folder=root,style=style,panel_mm=(p["w"],panel_height(item,p)-margin),
                         output=ext,numbered=item["labels"],crop=crop))
    from page_axes import resolve
    resolve(item,jobs,render)
    shared = None
    if cfg.get("share_y"):
        from matplotlib.ticker import MaxNLocator
        limits = [render(**job,probe=True) for job in jobs]
        lo,hi = min(r[0] for r in limits),max(r[1] for r in limits)
        ticks = MaxNLocator(nbins=5).tick_values(lo,hi)
        shared = float(ticks[0]),float(ticks[-1]),ticks
    for i,job in enumerate(jobs):
        root = job["folder"]
        warning = render(**job,shared=shared)
        if not ext:
            print(f"panel {i}",flush=True)
        for issue in json.loads((root/"proof.json").read_text("utf8")):
            notes.append(chr(65+i)+" · "+issue)
        if warning:
            notes.append(chr(65+i)+" · "+warning)
    if ext or cfg.get("legend"):
        with plt.rc_context({"pdf.fonttype":42,"svg.fonttype":"none"}):
            fig = plt.figure(figsize=(item["width"]/25.4,item["height"]/25.4))
            if cfg.get("legend"):
                profile = PROFILES.get(cfg.get("profile"),{})
                template("page_legend.py")["add_key"](fig,colors,cfg.get("family",profile.get("family","DejaVu Sans")),
                                                     cfg.get("font_pt",profile.get("font_pt",8)))
                fig.savefig(folder/"key.png",dpi=144,transparent=True)
            if item["labels"]:
                for i,p in enumerate(item["panels"]):
                    fig.text(p["x"]/item["width"],1-p["y"]/item["height"],chr(65+i),
                             va="top",weight="bold",fontsize=12,
                             family=item["uniform"].get("family","DejaVu Sans"))
            if ext:
                fig.savefig(folder/("labels."+ext),dpi=item["dpi"],transparent=True)
            plt.close(fig)
    (folder/"warnings.json").write_text(json.dumps(notes),"utf8")


if __name__=="__main__":
    build(Path.cwd(),sys.argv[1])
