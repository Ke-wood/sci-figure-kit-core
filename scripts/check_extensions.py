"""CLI acceptance example. The input records are synthetic."""
import json
from pathlib import Path
import subprocess
import sys

CLI = Path(__file__).resolve().parents[1]/"figure.py"


def check(root):
    root.mkdir()
    def run(action,**kwargs):
        p = subprocess.run([sys.executable,"-I",str(CLI),"run","-"],cwd=root,
            input=json.dumps(dict(action=action,**kwargs)).encode(),capture_output=True,timeout=600)
        result = json.loads(p.stdout)
        assert not p.returncode,(result,p.stderr[-400:])
        print(action,kwargs.get("dest",""),flush=True)
        return result
    caps = run("discover")["extensions"]
    assert not caps["issues"],caps["issues"]
    (root/"trial.csv").write_text("Group,Response\n"+"".join(f"{g},{v+d}\n"
         for g,d in zip(["Control","Low","High"],[0,3,6]) for v in [4,6,6,7,7.1,8,10,12]),"utf8")
    run("extend",source="trial.csv",extension=dict(id="sci-figure/summary"),unit="animal",dest="summary")
    assert not list((root/"summary").glob("*.png"))
    original = (root/"summary/estimates.csv").read_bytes()
    bars = [dict(id="sci-figure/bars",params=dict(width=.70)),dict(id="khroma/muted")]
    extra = [dict(id="sci-figure/box",groups=["Low"]),dict(id="ggpubfigs/flank"),
             dict(id="ggpubfigs/error",params=dict(line="dashed"))]
    run("graph",source="summary",dest="bars",extensions=bars)
    run("graph",source="summary",dest="combined",extensions=bars+extra)
    run("remix",source="bars",graph="Graph 1",dest="edited",extensions=extra)
    def objects(path):
        return json.loads((root/path/"figure-studio.json").read_text("utf8"))["data"]["objects"]
    a,b,c = objects("bars/project"),objects("edited"),objects("combined/project")
    assert a[:2]==b[:2] and b[2]["appearance"]==c[2]["appearance"]
    assert len(a[2]["extensions"])==2 and len(b[2]["extensions"])==5
    assert original==(root/"summary/estimates.csv").read_bytes()
    run("layout",graphs=["bars","combined"],dest="panels",options=dict(height=96))
    run("export_layout",source="panels",dest="page")
    run("extend",source="trial.csv",extension=dict(id="sci-figure/anova"),unit="animal",dest="anova")
    run("graph",source="anova",dest="anova-bars",extensions=[dict(id="sci-figure/anova-bar"),extra[-1]])
    print("PASS",flush=True)


if __name__=="__main__":
    check(Path(sys.argv[1]).resolve())
