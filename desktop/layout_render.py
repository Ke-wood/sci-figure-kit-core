"""Isolated Layout renderer. Inputs contain only frozen statistics and style data."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from graph_worker import render,plt
from layout_model import validate_layout


def build(folder,ext):
    item = json.loads((folder/"layout.json").read_text("utf8"))
    validate_layout(item,{p["graph"]:"graph" for p in item["panels"]})
    margin = 6 if item["labels"] else 0
    notes = []
    for i,p in enumerate(item["panels"]):
        root = folder/str(i)
        style = json.loads((root/"appearance.json").read_text("utf8"))
        fine = style.setdefault("fine",{})
        original = fine.get("publication",{})
        spec = {key:original[key] for key in ("family","font_pt","stroke_pt") if key in original}
        style["theme"] = item["uniform"].get("theme",style["theme"])
        spec.update({k:v for k,v in item["uniform"].items() if k!="theme"})
        spec["dpi"] = item["dpi"] if ext else 150
        fine["publication"] = spec
        crop = any(n.get("graph")==p["graph"] for n in item.get("annotations",[]))
        warning = render(root,style,panel_mm=(p["w"],p["h"]-margin),output=ext,numbered=item["labels"],crop=crop)
        for issue in json.loads((root/"proof.json").read_text("utf8")):
            notes.append(chr(65+i)+" · "+issue)
        if warning:
            notes.append(chr(65+i)+" · "+warning)
    if ext:
        with plt.rc_context({"pdf.fonttype":42,"svg.fonttype":"none"}):
            fig = plt.figure(figsize=(item["width"]/25.4,item["height"]/25.4))
            if item["labels"]:
                for i,p in enumerate(item["panels"]):
                    fig.text(p["x"]/item["width"],1-p["y"]/item["height"],chr(65+i),
                             va="top",weight="bold",fontsize=12,
                             family=item["uniform"].get("family","DejaVu Sans"))
            fig.savefig(folder/("labels."+ext),dpi=item["dpi"],transparent=True)
            plt.close(fig)
    (folder/"warnings.json").write_text(json.dumps(notes),"utf8")


if __name__=="__main__":
    build(Path.cwd(),sys.argv[1])
