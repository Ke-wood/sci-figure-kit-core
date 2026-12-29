"""Example external analysis. Robust summary, with no model or confidence claim."""
from pathlib import Path
import statistics
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sci_figure_kit as kit


def median_iqr(table,options):
    groups = {}
    for name,value in table["rows"]:
        groups.setdefault(name,[]).append(float(value))
    rows = []
    for name,values in groups.items():
        if len(values)<4:
            raise ValueError("This example requires at least four observations per group")
        lo,median,hi = statistics.quantiles(values,n=4,method=options["rule"])
        rows.append([name,median,lo,hi,"IQR"])
    return kit.table(["label","estimate","low","high","interval"],rows,"Intervals")


if __name__=="__main__":
    method = kit.Analyzer("lab/median","1.0",["Long"],
        {"rule":dict(label="Quartile rule",type="choice",choices=["inclusive","exclusive"],default="inclusive")},
        median_iqr)
    data = kit.table(["Group","Response"],[[g,x+d] for g,d in zip("AB",[0,3]) for x in range(1,6)])
    dest = Path(sys.argv[1])
    result = method.run(data,dest/"analysis","animal")
    assert kit.verify(result)["method"]=="intervals"
    assert not list(result.glob("*.png"))
    assert kit.dispatch(dict(action="inspect",source=str(result)))["extensions"][0]["id"]=="lab/median"
    kit.graph(result,dest/"plot")
    print("PASS")
