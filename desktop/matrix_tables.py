"""Report and archive tables from a frozen matrix analysis."""
def tables(r):
    if r["method"] in ("volcano","forest","enrich"):
        title = {"volcano":"Features","forest":"Studies","enrich":"Terms"}[r["method"]]
        return {title:[list(r["items"][0])]+[list(v.values()) for v in r["items"]],
                "Summary":[["Metric","Value"]]+[list(pair) for pair in r["summary"].items()]}
    names = r["variables"]
    if r["method"] in ("pearson","spearman"):
        pairs = r["pairs"]
        keys = list(pairs[0])
        if "q_perm" in keys:
            keys = ["first","second","n","r","lower95","upper95","p_perm","q_perm","valid_boot","p","q"]
        return {"Correlation":[["Variable",*names]]+[[name,*row] for name,row in zip(names,r["correlation"])],
                "Pairs":[keys]+[[a[k] for k in keys] for a in pairs]}
    if r["method"]=="cluster":
        col = r["col_order"]
        z = [["Sample",*[names[j] for j in col]]]
        z.extend([r["ids"][i],*[r["z"][i][j] for j in col]] for i in r["row_order"])
        branches = [["Node","Variables","Height","Support","Valid","Attempts"]]
        members = [[s] for s in names]
        for (a,b,height,_),support in zip(r["col_linkage"],r["support"]):
            merged = members[int(a)]+members[int(b)]
            branches.append([len(members)," · ".join(merged),height,support,r["valid_boot"],r["bootstrap"]])
            members.append(merged)
        return {"Ordered Z":z,"Branches":branches,
                "Row order":[["Position","Sample"]]+[[k+1,r["ids"][i]] for k,i in enumerate(r["row_order"])],
                "Column order":[["Position","Variable"]]+[[k+1,names[i]] for k,i in enumerate(col)]}
    pcs = [f"PC{i+1}" for i in range(r["rank"])]
    return {"Variance":[["PC","Eigenvalue","Ratio","Cumulative","lower95","upper95"]]+
            list(map(list,zip(pcs,r["eigenvalues"],r["variance_ratio"],r["cumulative"],r["lower95"],r["upper95"]))),
            "Scores":[["Sample",*pcs]]+[[s,*v] for s,v in zip(r["ids"],r["scores"])],
            "Loadings":[["Variable",*pcs]]+[[s,*v] for s,v in zip(names,r["loadings"])]}
