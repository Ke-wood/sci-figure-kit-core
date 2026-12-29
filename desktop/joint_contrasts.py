"""Read only validated expression snapshots with the same model and samples."""
from math import isclose


def validate_joint(plan):
    info = plan.get("joint")
    if (set(plan)!={"method","joint","unit","interval","annotation"} or plan["unit"]!="feature"
            or plan["annotation"]!="none" or plan["interval"]!="Model intervals"
            or not isinstance(info,dict) or set(info)!={"sources","direction","top","focus","mask","exact"}
            or not isinstance(info["sources"],list) or not 2<=len(info["sources"])<=8
            or any(not isinstance(s,str) for s in info["sources"])
            or len(set(info["sources"]))!=len(info["sources"])
            or info["direction"] not in ("Both","Up","Down")
            or type(info["top"])!=int or not 1<=info["top"]<=100
            or not isinstance(info["focus"],str) or not isinstance(info["mask"],str)
            or len(info["mask"])!=len(info["sources"]) or "1" not in info["mask"]
            or set(info["mask"])-{"1","0"} or type(info["exact"])!=bool):
        raise ValueError("请核对所选比较、方向和交集参数")


def joint_request(table,plan,reports,items):
    cfg = plan["joint"]
    names,hashes,weights,series = [],[],[],[]
    model = None
    for index,uid in enumerate(cfg["sources"],1):
        result = reports.get(uid) if reports else None
        if not result or not result.snapshot:
            raise ValueError("所选对比缺少有效结果，请先重新运行")
        parent = items[uid]
        spec = parent["plan"]
        design = spec.get("design",{})
        if not design or parent["source"]!=table["id"]:
            raise ValueError("请使用同一表达矩阵和 SampleInfo 创建的对比")
        s = dict(result.tables["Summary"][1:])
        signature = (spec["method"],design["sheet"],sorted(design.get("adjust",[])),spec["unit"],
                     s["packages"],s["R"],result.tables["Samples"])
        if model is not None and signature!=model:
            raise ValueError("需使用相同模型、样本表、控制项、实验单位、R 与包版本")
        model = signature
        vector = [v for k,v in sorted(design["weights"].items())]
        if any(len(w)==len(vector) and all(isclose(x,y,abs_tol=1e-12) for x,y in zip(w,vector)) for w in weights):
            raise ValueError("选择中有重复 Contrast")
        weights.append(vector)
        names.append(f"C{index} · {s['comparison']} vs {s['reference']}")
        hashes.append(result.snapshot["sha256"])
        features = result.tables["Features"]
        cols = [features[0].index(k) for k in ("label","log2FC","q","lower95","upper95","status")]
        values = {}
        for raw in features[1:]:
            feature,*entry = [raw[j] for j in cols]
            if feature in values:
                raise ValueError("特征 ID 重复")
            values[feature] = entry
        if series and values.keys()!=series[0].keys():
            raise ValueError("来源特征集合不一致")
        series.append(values)
    rows = [[g,*[values[g] for values in series]] for g in series[0]]
    return dict(plan=plan,source_name=table["name"],source_layout=table["layout"],
                columns=["Feature",*names],source_columns=["Feature",*names],rows=rows,
                parents=hashes,engine=s["engine"])


def joint_tables(result):
    names = result["names"]
    codes = [f"C{i+1}" for i in range(len(names))]
    cols = ["Feature","Membership",*[f"{k} {v}" for k in codes for v in ("log2FC","q","status")]]
    out = {"Summary":[["Metric","Value"]]+[list(v) for v in result["summary"].items()],
           "Contrasts":[["Contrast","Up","Down","Source SHA256"]]+[
               [name,*counts,sha] for name,counts,sha in zip(names,result["counts"],result["parents"])],
           "Features":[cols,*result["table"]],
           "Heatmap":[["Feature",*names],*result["heat"]],
           "Effects":[["Contrast","log2FC","q","lower95","upper95","status"]]+[
               [name,*cell] for name,cell in zip(names,result["forest"])]}
    selected = set(result["selected"])
    out["Intersection"] = [cols,*[row for row in result["table"] if row[0] in selected]]
    out["Regions"] = [["Membership","Contrasts","Exact count"]]+[
        [code," + ".join(k for k,bit in zip(codes,code) if bit=="1"),count]
        for code,count in sorted(result["regions"].items(),key=lambda item:(-item[1],item[0]))]
    return out
