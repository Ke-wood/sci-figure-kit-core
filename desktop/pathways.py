"""Local GMT imports and expression snapshot bindings. No project file paths."""
from hashlib import sha256
import math

PATHWAYS = ("ora","gsea")
LIMIT = 5*1024*1024


def parse_gmt(text):
    if not isinstance(text,str) or len(text.encode("utf8"))>LIMIT:
        raise ValueError("GMT 超过 5 MiB，请使用独立的功能库")
    sets = {}
    for i,line in enumerate(text.splitlines(),1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [v.strip() for v in line.split("\t")]
        name = parts[0]
        members = list(dict.fromkeys(g for g in parts[2:] if g))
        if not name or not name.isprintable() or name in sets or not members:
            raise ValueError(f"GMT 第 {i} 行需唯一名称、描述列及至少一个 ID，用 Tab 分隔")
        sets[name] = members
    if not 1<=len(sets)<=15000:
        raise ValueError("需 1–15000 个基因集")
    return sets


def validate_pathway(plan):
    info = plan.get("pathway")
    if (not isinstance(info,dict) or set(info)!={"upstream","library","direction","gmt"}
            or not isinstance(info["upstream"],str) or info["library"] not in ("GO","KEGG","Custom")
            or info["direction"] not in ("Up","Down","Both")
            or not isinstance(info["gmt"],str) or not 0<len(info["gmt"])<=LIMIT
            or plan["annotation"]!="none"
            or plan["interval"]!=("95% CI" if plan["method"]=="ora" else "Permutation FDR")
            or (plan["method"]=="gsea" and info["direction"]!="Both")):
        raise ValueError("富集分析参数无效")


def pathway_request(table,plan,parent):
    if not parent or not parent.snapshot or "Features" not in parent.tables:
        raise ValueError("请先运行关联的差异分析")
    features = parent.tables["Features"]
    cols = ["label","log2FC","q","statistic","status"]
    indices = [features[0].index(k) for k in cols]
    summary = dict(parent.tables["Summary"][1:])
    edge = summary["engine"]=="edgeR QL"
    rows = []
    for feature in features[1:]:
        name,fc,q,stat,status = [feature[i] for i in indices]
        if edge and stat is not None and fc is not None:
            stat = math.copysign(math.sqrt(stat),fc) if fc else 0.
        rows.append([name,fc,q,stat,status])
    return dict(plan=plan,columns=cols,source_columns=cols,rows=rows,source_layout=table["layout"],
                source_name=table["name"],upstream_sha256=parent.snapshot["sha256"],
                gmt_sha256=sha256(plan["pathway"]["gmt"].encode("utf8")).hexdigest(),
                contrast=summary["comparison"]+" vs "+summary["reference"],engine=summary["engine"])
