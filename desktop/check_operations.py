"""End-to-end separated compute, plotting, integrity and renderer tests."""
from pathlib import Path
import sys
from unittest.mock import patch
import operations as op


def overlay(ctx):
    assert ctx["api"]=="sci-figure/renderer/1"
    yield dict(kind="line",name="Threshold",x=[0,1],y=[.72,.72],space="axes",color="#AC5027")
    yield dict(kind="text",name="Caption",x=.06,y=.77,text="Reference",space="axes")


def run(dest,methods):
    data = op.table(["Group","Response"],[[name,v+d] for name,d in zip("ABC",[0,3,7])
        for v in [1,3,4,5,9,11]])
    pairs = op.table(["id","A","B"],[[i,i,i+(i%3)+1] for i in range(1,9)],"Pairs")
    for method in methods:
        source = pairs if method.startswith("pair_") else data
        if method=="intervals":
            source = op.table(["label","estimate","low","high","interval"],
                              [["X",2,1,3,"95% CI"],["Y",4,2,7,"95% CI"]],"Intervals")
        if method=="pearson":
            source = op.table(["ID","a","b"],[[str(i),i,i%4] for i in range(1,16)],"Matrix")
        result = op.analyze(source,dest/method,method,"sample")
        assert not list(result.glob("*.png"))
        before = op.digest(result/"analysis.json")
        with patch.object(op,"analyze",side_effect=AssertionError),patch("analysis_worker.execute",side_effect=AssertionError):
            fig = op.graph(result,dest/(method+"-graph"),renderer=overlay)
        assert op.digest(result/"analysis.json")==before
        assert "Reference" in (fig/"out.svg").read_text("utf8")
        assert (fig/"project"/"figure-studio.json").is_file()
        print("OK",method,flush=True)


if __name__=="__main__":
    run(Path(sys.argv[1]),sys.argv[2:] or ["oneway","describe","games","pair_py","pair_r","kruskal","pearson","intervals"])
