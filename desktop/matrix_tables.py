"""Report and archive tables from a frozen matrix analysis."""
def tables(r):
    from methods import MODEL_SCRIPTS
    if r["method"] in MODEL_SCRIPTS:
        return r["tables"]
    if r["method"]=="joint":
        from joint_contrasts import joint_tables
        return joint_tables(r)
    if r["method"]=="expr_qc":
        from expression_qc import qc_tables
        return qc_tables(r)
    if r["method"] in ("ora","gsea"):
        keys = list(r["items"][0])
        out = {"Terms":[keys]+[[v[k] for k in keys] for v in r["items"]],
               "Summary":[["Metric","Value"]]+[list(pair) for pair in r["summary"].items()]}
        if "curve" in r:
            hits = set(r["positions"])
            out["Running ES"] = [["Rank","ES","Hit"]]+[[i+1,v,int(i in hits)] for i,v in enumerate(r["curve"])]
        return out
    if r["method"] in ("volcano","forest","enrich"):
        title = {"volcano":"Features","forest":"Studies","enrich":"Terms"}[r["method"]]
        out = {title:[list(r["items"][0])]+[list(v.values()) for v in r["items"]],
                "Summary":[["Metric","Value"]]+[list(pair) for pair in r["summary"].items()]}
        if "model" in r:
            spec = r["model"]
            if "adjust" in spec:
                fields = list(spec["adjust"])
                out["SampleInfo"] = [["Sample","Group",*fields]]+[
                    [s[0],s[1],*[spec["adjust"][k][i] for k in fields]] for i,s in enumerate(r["samples"])]
                out["Encoding"] = [["Field","Reference","Mean","SD"]]+[
                    [k,e.get("reference"),e.get("mean"),e.get("sd")] for k,e in spec["encoding"].items()]
            out["Contrast"] = [["Coefficient","Weight"]]+[list(pair) for pair in zip(spec["columns"],spec["contrast"])]
            out["Model matrix"] = [["Sample",*spec["columns"]]]+[[s[0],*row] for s,row in zip(r["samples"],spec["matrix"])]
        if "samples" in r:
            out["Samples"] = [["Sample","Group","Normalization factor"],*r["samples"]]
        return out
    names = r["variables"]
    if r["method"] in ("pearson","spearman"):
        pairs = r["pairs"]
        keys = list(pairs[0])
        if "q_perm" in keys:
            keys = ["first","second","n","r","lower95","upper95","p_perm","q_perm","valid_boot","p","q"]
        return {"Correlation":[["Variable",*names]]+[[name,*row] for name,row in zip(names,r["correlation"])],
                "Pairs":[keys]+[[a[k] for k in keys] for a in pairs]}
    groups = r.get("sample_groups")
    labels = ["Sample","Group"] if groups else ["Sample"]
    samples = [[s,groups[i]] if groups else [s] for i,s in enumerate(r["ids"])]
    if r["method"]=="cluster":
        col = r["col_order"]
        z = [[*labels,*[names[j] for j in col]]]
        z.extend([*samples[i],*[r["z"][i][j] for j in col]] for i in r["row_order"])
        branches = [["Node","Variables","Height","Support","Valid","Attempts"]]
        members = [[s] for s in names]
        for (a,b,height,_),support in zip(r["col_linkage"],r["support"]):
            merged = members[int(a)]+members[int(b)]
            branches.append([len(members)," · ".join(merged),height,support,r["valid_boot"],r["bootstrap"]])
            members.append(merged)
        return {"Ordered Z":z,"Branches":branches,
                "Row order":[["Position",*labels]]+[[k+1,*samples[i]] for k,i in enumerate(r["row_order"])],
                "Column order":[["Position","Variable"]]+[[k+1,names[i]] for k,i in enumerate(col)]}
    pcs = [f"PC{i+1}" for i in range(r["rank"])]
    out = {"Variance":[["PC","Eigenvalue","Ratio","Cumulative","lower95","upper95"]]+
            list(map(list,zip(pcs,r["eigenvalues"],r["variance_ratio"],r["cumulative"],r["lower95"],r["upper95"]))),
            "Scores":[[*labels,*pcs]]+[[*s,*v] for s,v in zip(samples,r["scores"])],
            "Loadings":[["Variable",*pcs]]+[[s,*v] for s,v in zip(names,r["loadings"])]}
    if "ellipses" in r:
        regions = r["ellipses"]
        out["Mean regions"] = [list(regions[0])]+[list(row.values()) for row in regions]
    return out
