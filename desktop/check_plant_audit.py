"""Compare numerical exports and actual SVG geometry to independent R results."""
import csv
import json
import math
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET


def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))


def audit(root,reference):
    def close(a,b,tol=1e-9):
        assert math.isclose(float(a),float(b),rel_tol=0,abs_tol=tol),(a,b)
    result = json.loads((root/"oneway-analysis.json").read_text("utf8"))["diagnostics"][0]["anova"][0]
    ref = read(reference/"anova.csv")[0]
    for key,field in zip(("F","df","residual_df","p"),("F","df1","df2","p")):
        close(result[key],ref[field])
    pairs = read(root/"welch-comparisons.csv")
    expected = read(reference/"pairs.csv")
    assert len(pairs)==len(expected)==3
    for pair,row in zip(pairs,expected):
        assert (pair["first"],pair["second"])==(row["a"],row["b"])
        for key in ("difference","p","p_holm"):
            close(pair[key],row[key])
    groups = read(reference/"estimates.csv")
    raw = read(reference/"raw.csv")
    for method in ("oneway","welch"):
        rows = read(root/(method+"-estimates.csv"))
        assert len(rows)==len(groups)==3
        for row,group in zip(rows,groups):
            assert row["x"]==group["group"]
            for field in ("n","mean","lower","upper"):
                close(row[field],group[field])
    checks = {}
    for file in ("Box and points","Half violin","Figure-1","reopened","handoff-after"):
        tree = ET.parse(root/(file+".svg"))
        assert not tree.findall(".//{*}image")
        ids = [n.get("id") for n in tree.iter() if n.get("id")]
        assert len(set(ids))==len(ids)
        page = file in ("Figure-1","reopened")
        for prefix in (("L0_","L1_") if page else ("",)):
            nodes = {n.get("id")[len(prefix):]:n for n in tree.iter()
                     if n.get("id") and n.get("id").startswith(prefix)}
            def tick(key):
                node = nodes[key]
                return float(node.find(".//{*}text").text),float(node.find(".//{*}use").get("y"))
            v,y = tick("ytick_1")
            w,z = tick("ytick_2")
            def value(pos):
                return v+(float(pos)-y)*(w-v)/(z-y)
            distances = []
            for i,group in enumerate(groups,1):
                dots = nodes[f"sfk-axis-1-points-{i}-group-{i}"]
                xy = [(float(t.get("x")),float(t.get("y"))) for t in dots.findall(".//{*}use")]
                truth = sorted(float(r["weight"]) for r in raw if r["group"]==group["group"])
                assert len(xy)==len(truth)==10
                for a,b in zip(sorted(value(p[1]) for p in xy),truth):
                    close(a,b,1e-5)
                distances.extend(math.dist(a,b) for a,b in combinations(xy,2))
                path = nodes[f"sfk-axis-1-error-{3*i-2}-group-{i}"].find("{*}path").get("d").split()
                for pos,key in zip((path[2],path[5]),("lower","upper")):
                    close(value(pos),group[key],1e-5)
            labels = [n.find(".//{*}text").text for k,n in nodes.items() if k.startswith("sig-label-")]
            assert labels==([] if file=="Box and points" or prefix=="L0_" else ["0.028"]),labels
            checks[file+prefix] = round(min(distances),5)
            assert min(distances)>math.sqrt(15)+.85,checks
    assert checks["Figure-1L0_"]==checks["reopenedL0_"] and checks["Figure-1L1_"]==checks["reopenedL1_"]
    report = dict(anova=result,comparisons=pairs,svg_min_center_spacing_pt=checks)
    (root/"validation.json").write_text(json.dumps(report,indent=2),"utf8")
    print("PASS R reference, vector geometry, group intervals and adjusted labels",checks)


if __name__=="__main__":
    import sys
    audit(*map(Path,sys.argv[1:]))
