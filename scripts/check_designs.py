"""Check within-unit alignment, fixed effects, and figure invariants."""
import json
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
from statsmodels.formula.api import ols
from statsmodels.stats.anova import anova_lm
from statsmodels.stats.weightstats import DescrStatsW

import studio_data as sd
from studio_analysis import calculate, comparisons


def run(root):
    frame = pd.DataFrame(dict(id=list("012120201"),x=list("AAABBBCCC"),
                              y=[1,2,3,4,8,2,9,5,7])).astype(str)
    paired = dict(x="x",y="y",group="",subject="id",design="repeated",chart="dot",
                  error="SEM",compare=True,annotation="letters")
    def render(tag,df,opt,previous=None):
        d=root/tag
        d.mkdir()
        p=sd.preview([list(df.columns)]+df.values.tolist(),opt,d,previous)
        info=json.loads((p/"analysis.json").read_text("utf8"))
        sd.save(p,root)
        print(tag,info["method"],info["reused"],flush=True)
        return p,info

    _,info=render("matched",frame,paired)
    assert info["diagnostics"][0]["subjects"]==3
    for mode,df in [("paired",frame.iloc[:6]),("repeated",frame)]:
        opts=dict(paired,design=mode)
        clean,_=calculate(df,opts,[])
        res=comparisons(clean,opts)
        ref=DescrStatsW([-1,-2,-5])
        np.testing.assert_allclose(res.iloc[0].p,ref.ttest_mean(0)[1])
        np.testing.assert_allclose(res.iloc[0][["lower95","upper95"]].astype(float),ref.tconfint_mean())
    for bad in [frame.iloc[:-1],pd.concat([frame,frame.iloc[:1]]),frame.assign(id="")]:
        try:
            calculate(bad,paired,[])
        except ValueError:
            continue
        raise AssertionError("invalid subject layout")
    df=pd.DataFrame([(a,b,str(3+i+j+i*j+q)) for i,a in enumerate("ABC")
                     for j,b in enumerate("XY") for q in (0,.2,-.1)],columns=["x","g","y"])
    opt=dict(chart="heat",x="x",y="y",group="g",error="SD",design="factorial",independent=True)
    heat,info=render("heat",df,opt)
    assert info["presentation"]["grid"] is False
    assert info["presentation"]["scale"] == ["category","category"]
    assert "n=3" in (heat/"out.svg").read_text("utf8")
    table=anova_lm(ols("y ~ C(x)*C(g)",data=df.assign(y=df.y.astype(float))).fit(),typ=2)
    for row,(_,ref) in zip(info["diagnostics"][0]["anova"],table.iterrows()):
        np.testing.assert_allclose([row["F"],row["p"]],[ref.F,ref["PR(>F)"]],rtol=1e-8)
    panels,info=render("panels",df,dict(opt,chart="panels",mono=True),heat)
    assert info["reused"] and (panels/"estimates.csv").read_bytes()==(heat/"estimates.csv").read_bytes()
    lined,info=render("lined",df,dict(opt,heat_lines=True,palette="okabe"),heat)
    assert info["presentation"]["grid"] and info["presentation"]["colors"]=="cividis"
    assert info["reused"] and (lined/"estimates.csv").read_bytes()==(heat/"estimates.csv").read_bytes()
    try:
        calculate(df.iloc[:-1],opt,[])
    except ValueError:
        pass
    else:
        raise AssertionError("unbalanced design")
    print("Paired, repeated, two-factor F and P, invalid designs and heatmap/panel reuse OK")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
