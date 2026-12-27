"""Offline palette comparison and optional label placement for figkit projects."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")
from matplotlib import colors
import numpy as np

HERE = Path(__file__).resolve().parent


def relative_luminance(hexes):
    rgb = np.array([colors.to_rgb(c) for c in hexes])
    linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
    return linear @ [.2126, .7152, .0722]


def grayscale(hexes):
    y = relative_luminance(hexes)
    gray = np.where(y <= .0031308, y*12.92, 1.055*y**(1/2.4)-.055)
    return [colors.to_hex((x,x,x)) for x in gray]


def merge(palettes):
    records = {}
    for name, kind, hexes in palettes:
        key = tuple(colors.to_hex(c).upper() for c in hexes)
        if not key:
            raise ValueError(name)
        y = relative_luminance(key)
        entry = records.setdefault((kind,key), dict(sources=[],kind=kind,hex=list(key),
            gray=grayscale(key), distinct_gray=len(set(grayscale(key))),
            monotonic=bool(np.all(np.diff(y)>=0) or np.all(np.diff(y)<=0))))
        entry["sources"].append(name)
    return list(records.values())


def r_helper(*args):
    result = subprocess.run([sys.executable, str(HERE/"run_r.py"), str(HERE/"palette.R"),
                             *args], capture_output=True, encoding="utf8", errors="replace")
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout.strip().splitlines()


def collect(active):
    items, notes = [], []
    for name in ["viridis", "cividis"]:
        items.append(("matplotlib/"+name, "sequential",
                      matplotlib.colormaps[name](np.linspace(0,1,12))))
    if "colorcet" in active:
        try:
            import colorcet
            items.append(("colorcet/fire","sequential",colorcet.cm.fire(np.linspace(0,1,12))))
        except ImportError as exc:
            notes.append(str(exc))
    if "palettable" in active:
        try:
            from palettable.colorbrewer.qualitative import Set2_8
            items.append(("palettable/Set2","categorical",Set2_8.hex_colors))
        except ImportError as exc:
            notes.append(str(exc))
    for mid in sorted(set(active) & {"paletteer","ggpubfigs","khroma"}):
        try:
            name,*hexes = r_helper(mid)[0].split()
            items.append((name,"categorical",hexes))
        except (RuntimeError, IndexError) as exc:
            notes.append(f"{mid}: {exc}")
    return merge(items),notes


def intersections(texts):
    boxes = [label.get_window_extent() for label in texts]
    return int(sum(a.overlaps(b) for a,b in combinations(boxes,2)))


def place_labels(ax, texts, seed=0):
    """Run after layout. Return measured overlaps, even if adjustment is unavailable."""
    fig = ax.figure
    fig.canvas.draw()
    before = intersections(texts)
    method = "unchanged"
    if before:
        try:
            from adjustText import adjust_text
        except ImportError:
            return {"before":before,"after":before,"method":"adjustText unavailable"}
        state = np.random.get_state()
        initial = [(t.get_position(), t.get_ha(), t.get_va()) for t in texts]
        try:
            np.random.seed(seed)
            adjust_text(texts, ax=ax, iter_lim=250)
            fig.canvas.draw()
            method = "adjustText"
            if intersections(texts) > before:
                for label,(pos,ha,va) in zip(texts,initial):
                    label.set_position(pos)
                    label.set_ha(ha)
                    label.set_va(va)
                method = "restored"
        finally:
            np.random.set_state(state)
    fig.canvas.draw()
    return dict(before=before,after=intersections(texts),method=method)


def preview(rows,out):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    plt.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42,"svg.fonttype":"none"})
    fig, axes = plt.subplots(len(rows),1,figsize=(7.2,.78*len(rows)+.65),squeeze=False)
    fig.subplots_adjust(left=.04,right=.96,top=1-.53/fig.get_figheight(),bottom=.035,hspace=.25)
    fig.text(.04,1-.26/fig.get_figheight(),"Palette comparison",weight="bold",fontsize=13)
    fig.text(.96,1-.26/fig.get_figheight(),"sRGB    /    Grayscale    /    Deutan",ha="right",fontsize=8)
    for ax,row in zip(axes[:,0],rows):
        ax.axis("off")
        ax.text(0,.84,"  +  ".join(row["sources"]),fontsize=8,weight="bold")
        ax.text(1,.84,row["kind"],fontsize=8,ha="right")
        for i,field in enumerate(("hex","gray","deutan")):
            strip=row.get(field,[])
            for j,c in enumerate(strip):
                ax.add_patch(Rectangle((j/len(strip),.51-i*.25),1/len(strip),.235,
                                       facecolor=c,edgecolor="none"))
            if not strip:
                ax.text(.5,.06,"Simulation unavailable",fontsize=7,ha="center")
    for ext in ("png","svg","pdf"):
        fig.savefig(out/("palettes."+ext),dpi=300)
    plt.close(fig)


def main():
    import mod
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    # Source checkouts keep manifests in a sibling repository. Packaged
    # installations must continue to honour their own selected subset.
    sibling = HERE.parents[1]/"mods/mods"
    if not (Path(mod.MODS_DIR)/"_catalog.json").is_file() and (sibling/"_catalog.json").is_file():
        mod.MODS_DIR = str(sibling)
    cfg,_=mod.load_config()
    rows,notes=collect(mod._installed_ids(cfg))
    try:
        values=[x for row in rows for x in row["hex"]]
        simulated=r_helper("deutan",*values)[0].split()
        if len(values)!=len(simulated):
            raise RuntimeError("Incomplete simulation")
        for row in rows:
            row["deutan"]=simulated[:len(row["hex"])]
            del simulated[:len(row["hex"])]
    except (RuntimeError,IndexError) as exc:
        notes.append(str(exc))
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/"palettes.json").write_text(json.dumps(dict(rows=rows,notes=notes),indent=2),encoding="utf8")
    preview(rows,args.out)
    print(len(rows),"unique palettes",notes)


if __name__=="__main__":
    main()
