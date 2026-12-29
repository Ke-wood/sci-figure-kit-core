"""Exercise the public CLI as an external client, in a new directory."""
import json
from pathlib import Path
import subprocess
import sys

cli = Path(__file__).resolve().parents[1]/"figure.py"


def test(root):
    root.mkdir()
    def call(action,fail=False,**kwargs):
        p = subprocess.run([sys.executable,"-I",str(cli),"run","-"],cwd=root,
            input=json.dumps(dict(action=action,**kwargs)).encode(),capture_output=True,timeout=600)
        result = json.loads(p.stdout)
        print(action,p.returncode,flush=True)
        assert bool(p.returncode)==fail,(result,p.stderr[-500:])
        return result
    caps = call("discover")
    assert len(caps["methods"])>=41 and len(caps["domains"])>=4
    assert "Long" in call("discover",method="oneway")["columns"]
    (root/"data.csv").write_text("Group,Response\n"+"".join(
        f"{g},{v+d}\n" for g,d in zip("ABC",[0,3,7]) for v in [1,3,4,5,9,11]),"utf8")
    call("table",source="data.csv",dest="data")
    call("analyze",source="data",dest="stats",method="oneway",unit="sample")
    assert not list((root/"stats").glob("*.png"))
    assert call("inspect",source="stats")["verified"]
    before = (root/"stats/analysis.json").read_bytes()
    call("graph",source="stats",dest="first",layers=[
        dict(kind="text",text="Trial",space="axes",x=.12,y=.9)])
    call("inspect",source="first")
    objects = call("inspect",source="first/project")["objects"]
    key = next(o["id"] for o in objects if o["kind"]=="analysis")
    call("project_result",analysis=key,source="first/project",dest="saved")
    assert before==(root/"saved/analysis.json").read_bytes()
    call("graph",source="saved",dest="bar",view="bar",points=False)
    call("graph",source="data",dest="cloud",split="right")
    (root/"bounds.csv").write_text("label,estimate,low,high,interval\nX,2,1,3,95% CI\nY,4,2,7,95% CI\n","utf8")
    call("intervals",source="bounds.csv",dest="bounds")
    call("layout",graphs=["first","cloud"],dest="panels")
    call("export_layout",source="panels",dest="page")
    for ext in ["pdf","png","svg"]:
        assert (root/"page"/("page."+ext)).stat().st_size>500
    (root/"network.csv").write_text("source,target,weight\nA,B,0.6\nB,C,0.8\nC,A,0.9\nC,D,0.5\n","utf8")
    call("domain",method="network_profile",source="network.csv",dest="network")
    call("graph",fail=True,source="stats",dest="bad",renderer="forbidden")
    call("graph",fail=True,source="stats",dest="first")
    assert before==(root/"stats/analysis.json").read_bytes()
    estimates = root/"saved/estimates.csv"
    original = estimates.read_bytes()
    try:
        estimates.write_text("changed")
        call("graph",fail=True,source="saved",dest="bad")
    finally:
        estimates.write_bytes(original)
    assert not (root/"bad").exists()
    print("PASS",root)

if __name__=="__main__":
    test(Path(sys.argv[1]).resolve())
