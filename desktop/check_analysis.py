"""Integration checks. Run explicitly with the scientific Python interpreter."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from methods import prepare_input, RANK

WORKER = Path(__file__).with_name("analysis_worker.py").resolve()


def sample(method):
    kind,cols,rows = "Column",["A","B"],[[1,5],[2,6],[3,9],[5,10]]
    if method in ("kruskal","wilcoxon"):
        rows = [[i,2*i+8] for i in range(1,7)]
    if method=="friedman":
        cols = ["A","B","C"]
        rows = [[i,i+1,i+2] for i in range(1,13)]
    if method=="volcano":
        kind,cols,rows = "Volcano",["Feature","log2FC","p","SE"],[["a",1.2,.002,.25],["b",-.2,.63,.55]]
    if method=="forest":
        kind,cols,rows = "Forest",["Study","Effect","SE"],[["a",.3,.1],["b",.6,.25]]
    if method=="enrich":
        kind,cols = "Enrichment",["Term","Hits","Selected","SetSize","Background"]
        rows = [["a",5,12,15,100],["b",0,12,11,100]]
    if method in ("pearson","spearman","cluster","pca"):
        kind,cols = "Matrix",["ID","A","B","C"]
        rows = [[str(i),i,i%4,i%3+i/4] for i in range(1,17)]
    if method=="three":
        kind,cols = "ThreeWay",["A","B","C","Value"]
        rows = [[a,b,c,a*b+c+i] for a in range(2) for b in range(2) for c in range(2) for i in range(3)]
    if method in ("factorial","two_post"):
        kind,cols,rows = "Grouped",["Time","C","T"],[["A",2,7],["A",4,11],["B",6,12],["B",8,14]]
    if method=="fit":
        kind,cols,rows = "XY",["X","Y"],[[1,1],[2,3],[3,6],[4,7]]
    if method=="dose":
        kind,cols = "XY",["X","Y"]
        rows = [[x,5+90/(1+(x/10)**1.4)+d] for x in (0.1,0.5,1,5,10,25,50,100) for d in (-1,1)]
    table = dict(layout=kind,headers=cols,rows=[list(map(str,row)) for row in rows])
    plan = dict(method=method, annotation={"paired":"brackets","welch":"letters"}.get(method,"none"),
                unit="sample",interval="IQR" if method in RANK else "Branch support" if method=="cluster" else "95% CI")
    return prepare_input(table,plan)


def check(method):
    import pandas as pd
    from scipy.stats import ttest_ind, ttest_rel
    request = sample(method)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root/"request.json").write_text(json.dumps(request),encoding="utf8")
        proc = subprocess.run([sys.executable,"-I","-X","utf8",str(WORKER)],cwd=tmp,
                              capture_output=True,timeout=210)
        assert not proc.returncode, proc.stderr.decode("utf8","replace")[-800:]
        audit = json.loads((root/"analysis.json").read_text("utf8"))
        diag = audit["diagnostics"]
        if method in ("paired","welch"):
            result = pd.read_csv(root/"comparisons.csv").iloc[0]
            u,v = [1,2,3,5],[5,6,9,10]
            ref = ttest_rel(u,v) if method=="paired" else ttest_ind(u,v,equal_var=False)
            assert math.isclose(result.p_holm,ref.pvalue)
        if method=="oneway":
            assert math.isclose(diag[0]["anova"][0]["F"],ttest_ind([1,2,3,5],[5,6,9,10]).statistic**2)
        if method=="welch_anova":
            ref=ttest_ind([1,2,3,5],[5,6,9,10],equal_var=False)
            row=diag[0]["anova"][0]
            for key,expected in [("F",ref.statistic**2),("p",ref.pvalue),("residual_df",ref.df)]:
                assert math.isclose(row[key],expected)
        if method in RANK:
            row=diag[-1]["rank_test"][0]
            assert math.isclose(row["statistic"],{"wilcoxon":0,"kruskal":108/13,"friedman":24}[method])
            if method=="wilcoxon":
                assert math.isclose(row["p"],2/64)
            if method=="friedman":
                assert math.isclose(row["p"],math.exp(-12))
            table=pd.read_csv(root/"estimates.csv")
            assert "Q3" in table and "Q1" in table
        if method=="factorial":
            assert len(diag[0]["anova"])==3
            for row,ss in zip(diag[0]["anova"],[4*(6-8)**2+4*(10-8)**2, 8*3**2, 0]):
                assert math.isclose(row["F"],ss/(14/4),abs_tol=1e-12)
        if method=="fit":
            assert math.isclose(diag[0]["slope"],2.1)
        if method=="dose":
            assert math.isclose(diag[0]["effective_doses"][1]["Estimate"],10,rel_tol=.01)
        print(method,"OK",flush=True)


if __name__=="__main__":
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(check,["paired","welch","oneway","fit","factorial","dose","welch_anova",*RANK]))
