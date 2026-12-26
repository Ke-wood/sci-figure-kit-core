"""Independent reference checks for numerical contracts. Use --dose in assembled runtimes."""
from pathlib import Path
import json
import sys
import tempfile

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.weightstats import CompareMeans
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import cross_val_predict, LeaveOneOut

from studio_analysis import calculate, comparisons
import studio_data as sd


def main():
    opt=dict(x="x",y="y",group="",chart="dot",error="SEM",independent=True,compare=True)
    samples = [[1,3,5],[4,6,9,10],[9,11,15,16,20]]
    frame = pd.DataFrame([(str(i),str(v)) for i,g in enumerate(samples) for v in g],columns=["x","y"])
    clean, _ = calculate(frame,opt,[])
    pairs = comparisons(clean,opt)
    for row in pairs.itertuples():
        ref = CompareMeans.from_data(samples[int(row.first)],samples[int(row.second)])
        np.testing.assert_allclose([row.lower95,row.upper95],ref.tconfint_diff(usevar="unequal"))
        np.testing.assert_allclose(row.p,ref.ttest_ind(usevar="unequal")[1])
    np.testing.assert_allclose(pairs.p_holm,multipletests(pairs.p,method="holm")[1])
    diag=[]
    xy = pd.DataFrame(dict(x=list("12356"), y=list("14539")))
    calculate(xy,dict(opt,chart="fit",compare=False),diag)
    X,y=xy[["x"]].astype(float),xy.y.astype(float)
    pred = cross_val_predict(LinearRegression(),X,y,cv=LeaveOneOut())
    np.testing.assert_allclose(diag[0]["loocv_rmse"],np.sqrt(np.mean((y-pred)**2)))
    diag=[]
    calculate(xy.assign(x=list("11112")),dict(opt,chart="fit",compare=False),diag)
    assert diag[0]["loocv_rmse"] is None
    print("Welch, Holm, intervals, leave-one-out and singular fold OK",flush=True)
    if "--dose" in sys.argv:
        with tempfile.TemporaryDirectory() as d:
            rows = [["x","y"]]+[[str(v),str(100/(1+v/3)+.1*np.sin(i))]
                                 for i,v in enumerate(np.geomspace(.01,100,40))]
            p=sd.preview(rows,dict(opt,chart="dose",compare=False),d)
            audit=json.loads((p/"analysis.json").read_text("utf8"))
            assert abs(audit["diagnostics"][0]["effective_doses"][1]["Estimate"]-3)<.01
            assert len(pd.read_csv(p/"estimates.csv"))==150
            import xml.etree.ElementTree as ET
            ticks = {e.text for e in ET.parse(p/"out.svg").iter("{http://www.w3.org/2000/svg}text")}
            assert {"0.01","0.1","1","10","100"} <= ticks
            assert "mathdefault" not in (p/"out.svg").read_text("utf8")
            with tempfile.TemporaryDirectory() as other:
                right = sd.preview(rows,dict(opt,chart="dose",compare=False,mono=True),other,p)
                assert (p/"estimates.csv").read_bytes()==(right/"estimates.csv").read_bytes()
                assert json.loads((right/"analysis.json").read_text("utf8"))["reused"]
            print("LL.4 R to Python project and reuse OK")


if __name__=="__main__":
    main()
