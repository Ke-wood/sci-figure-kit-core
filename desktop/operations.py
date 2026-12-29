"""Headless P2 object boundary. No GUI state, global cwd changes or dynamic code from files."""
from contextlib import contextmanager
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from graph_style import defaults,validate_style,views
from linked import summarize,validate_links
from methods import METHODS,DOWNSTREAM,MODEL_SCRIPTS,RANK,prepare_input,validate_plan
from receipts import FILES,pack
from sheet_formats import descriptive
from chart_choices import DISTRIBUTIONS

HERE = Path(__file__).resolve().parent
RESULT = "sci-figure/AnalysisResult/1"
GRAPH = "sci-figure/GraphObject/1"


def dump(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2),"utf8")


def load(path):
    return json.loads(Path(path).read_text("utf-8-sig"))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@contextmanager
def output(dest):
    dest = Path(dest).absolute()
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("请选择新的输出目录 · "+str(dest))
    # Inherit the project directory ACL on Windows, including after atomic publication.
    root = dest.parent/(".figure-stage-"+uuid4().hex)
    root.mkdir()
    try:
        yield root
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(str(dest))
        root.rename(dest)
    except BaseException:
        shutil.rmtree(root,ignore_errors=True)
        raise


def table(columns,rows,layout="Long",name="Data"):
    data = dict(kind="table",id=str(uuid4()),name=name,layout=layout,headers=list(columns),
                rows=[["" if v is None else str(v) for v in row] for row in rows])
    validate_links(dict(objects=[data],draft=""))
    return data


def from_csv(source,layout="Long"):
    with Path(source).open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f,strict=True)
        return table(next(reader,[]),list(reader),layout)


def interval(method):
    return ("IQR" if method in RANK else "Source bounds" if method=="intervals" else
            "QL F-test" if method=="edger" else "Branch support" if method=="cluster" else
            "SD" if method=="describe" else "95% CI")


def capabilities():
    return {k:dict(label=v[0],layouts=list(v[1]),description=v[2],default_interval=interval(k),
                   inputs=["table","unit"]+(["variables"] if k in MODEL_SCRIPTS else []),
                   needs_parent=k in DOWNSTREAM,analysis_only=k!="intervals",
                   views=DISTRIBUTIONS if k=="describe" else views(k) or {"original":v[0]})
            for k,v in METHODS.items()}


def analyze(data,dest,method,unit,*,_trace=None,**options):
    """Run a validated plan using the same worker as Analyze. No figure is generated."""
    if method not in METHODS or not isinstance(unit,str) or not unit.strip():
        raise ValueError("请选择分析方法并注明实验单位")
    if method in DOWNSTREAM or "design" in options:
        raise ValueError("需要上游快照或样本表的计划请在项目中准备，再使用 analyze_request")
    validate_links(dict(objects=[data],draft=""))
    plan = dict(interval=interval(method),annotation="none")
    plan.update(options)
    plan.update(method=method,unit=unit)
    if method=="describe":
        if set(options)-{"interval"}:
            raise ValueError("描述统计只接受 interval")
        groups = summarize(descriptive(data),plan["interval"])
        with output(dest) as root:
            dump(root/"analysis.json",dict(desktop_plan=plan,groups=groups))
            with (root/"estimates.csv").open("w",encoding="utf-8-sig",newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["group","n","center","lower","upper","interval"])
                for n,v,m,e in groups:
                    bounds = e if isinstance(e,tuple) else (m-e,m+e)
                    writer.writerow([n,len(v),m,*bounds,plan["interval"]])
            seal(root,data,plan,["analysis.json","estimates.csv"],_trace)
        return Path(dest)
    return analyze_request(prepare_input(data,plan),dest,data,_trace)


def analyze_request(request,dest,data=None,_trace=None):
    plan = request["plan"]
    validate_plan(plan)
    if data is not None and prepare_input(data,plan)!=request:
        raise ValueError("来源与请求不符")
    with output(dest) as root:
        dump(root/"request.json",request)
        run = subprocess.run([sys.executable,"-I","-X","utf8",str(HERE/"analysis_worker.py"),"--analysis-only"],
                             cwd=root,capture_output=True,timeout=900)
        if run.returncode:
            raise ValueError(run.stderr.decode("utf8","replace")[-1200:])
        if any(p.suffix.lower() in (".pdf",".png",".svg") for p in root.rglob("*")):
            raise RuntimeError("统计流程意外生成图像")
        if (root/"rendered").exists():
            shutil.rmtree(root/"rendered")
        seal(root,data,plan,FILES[:6],_trace)
    return Path(dest)


def seal(root,data,plan,files,trace=None):
    dump(root/"source.json",data)
    checks = {n:digest(root/n) for n in [*files,"source.json"]}
    record = dict(schema=RESULT,plan=plan,files=checks)
    if trace:
        from extensions import validate_trace
        validate_trace(trace)
        record["extensions"] = trace
    dump(root/"result.json",record)


def verify(root):
    record = load(root/"result.json")
    plan = record["plan"]
    names = ["analysis.json","estimates.csv"] if plan["method"]=="describe" else FILES[:6]
    if "extensions" in record:
        from extensions import validate_trace
        validate_trace(record["extensions"])
    if record.get("schema")!=RESULT or set(record["files"])!={*names,"source.json"}:
        raise ValueError("统计结果清单无效")
    for n,value in record["files"].items():
        if (root/n).is_symlink() or digest(root/n)!=value:
            raise ValueError("统计结果文件已变更 · "+n)
    if load(root/"analysis.json")["desktop_plan"]!=plan:
        raise ValueError("分析参数与结果不符")
    return plan


def graph(source,dest,view=None,style=None,*,layers=(),renderer=None,project=True,points=True,extensions=None):
    """Render a frozen result or raw descriptive table. Renderer is an explicit in-process callable."""
    from graph_worker import render
    raw = isinstance(source,dict)
    if raw:
        data = source
        validate_links(dict(objects=[data],draft=""))
        plan = dict(method="describe",interval="SD")
        groups = summarize(descriptive(data),"SD")
    else:
        source = Path(source)
        plan = verify(source)
        data = load(source/"source.json")
    basic = plan["method"]=="describe"
    if basic and not raw:
        groups = load(source/"analysis.json")["groups"]
    if project and data is None:
        raise ValueError("独立请求没有完整项目来源，请指定 project=False")
    appearance = defaults({} if basic else plan)
    appearance.update(deepcopy(style or {}))
    fine = appearance.setdefault("fine",{})
    if not raw and fine.get("spread"):
        raise ValueError("冻结统计结果不能重新估计区间")
    if basic:
        if not 1<=len(groups)<=12:
            raise ValueError("描述图支持 1–12 组")
        chart = view or "dot"
        if chart not in DISTRIBUTIONS:
            raise ValueError("未知分布图型")
        appearance["view"] = "original"
        fine.setdefault("publication",{"dpi":300})
    else:
        chart = "dot"
        appearance["view"] = view or appearance["view"]
        if appearance["view"] not in (views(plan["method"]) or {"original":None}):
            raise ValueError("图型不适用于该结果")
    if layers:
        fine["hybrid"] = list(deepcopy(layers))
    trace = []
    if extensions is not None:
        from extensions import discover,compose
        obj = compose(discover()["entries"],extensions,dict(style=chart,appearance=appearance,points=points),plan,data)
        appearance,chart,trace = obj["appearance"],obj["style"],obj["extensions"]
    validate_style(appearance)
    with output(dest) as root:
        if basic:
            dump(root/"description.json",dict(chart=chart,points=points,groups=groups,error=plan["interval"]))
        else:
            for name in FILES[:6]:
                shutil.copyfile(source/name,root/name)
        warning = render(root,appearance,preview=lambda:True,renderer=renderer)
        validate_style(appearance)
        if not raw:
            verify(source)
        dump(root/"graph.json",dict(schema=GRAPH,view=chart if basic else appearance["view"],
             appearance=appearance,source=data,plan=plan,points=points,warning=warning,extensions=trace,
             provenance=None if raw else digest(source/"result.json")))
        if project:
            origin = [] if raw else load(source/"result.json").get("extensions",[])
            write_graph_project(root,data,plan,appearance,chart,points,trace,origin)
    return Path(dest)


def write_graph_project(root,data,plan,appearance,chart,points,trace=(),origin=()):
    ids = [str(uuid4()) for _ in range(4)]
    analysis = dict(id=ids[0],name="Analysis 1",kind="analysis",source=data["id"],error=plan["interval"])
    if plan["method"]!="describe":
        analysis.update(plan=plan,snapshot=pack(root,data["id"]))
    if data["name"].casefold() in ("analysis 1","graph 1"):
        data = dict(data,name="Source table")
    graph = dict(id=ids[1],name="Graph 1",kind="graph",source=ids[0],style=chart,points=points,appearance=appearance)
    if trace:
        graph["extensions"] = trace
    if origin:
        analysis["extensions"] = origin
    project = dict(objects=[data,analysis,graph],draft="")
    validate_links(project)
    dest = root/"project"
    dest.mkdir()
    target = dest/"figure-studio.json"
    dump(target,dict(format="figure-studio/2",id=ids[2],version=ids[3],data=project))
    if target.stat().st_size>64*1024*1024:
        raise ValueError("项目超过 64 MiB")


def custom(source,dest,renderer,*,dpi=300):
    """Render an arbitrary trusted Python figure. No executable content is read from a project."""
    import matplotlib
    if "matplotlib.pyplot" not in sys.modules:
        matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.figure import Figure
    from publication_spec import validate_publication
    validate_publication({"dpi":dpi})
    if isinstance(source,dict):
        payload = dict(source=deepcopy(source),result=None)
    else:
        root = Path(source)
        verify(root)
        payload = dict(source=load(root/"source.json"),result=load(root/"analysis.json"))
    with output(dest) as target:
        dump(target/"input.json",payload)
        with plt.rc_context({"text.parse_math":False,"pdf.fonttype":42,"svg.fonttype":"none"}):
            fig = renderer(payload)
            if not isinstance(fig,Figure):
                raise TypeError("Custom renderer must return a Matplotlib Figure")
            try:
                for ext in ("png","svg","pdf"):
                    fig.savefig(target/("out."+ext),dpi=dpi)
                dump(target/"graph.json",dict(schema="sci-figure/ScriptGraph/1",dpi=dpi,
                     renderer=getattr(renderer,"__name__","callable"),input_sha256=digest(target/"input.json")))
            finally:
                plt.close(fig)
    return Path(dest)


def layout(graphs,dest,*,columns=2,width=183,height=150,uniform=None,dpi=300,boxes=None):
    """Compose already rendered graph projects and preserve links without re-analysis."""
    from layout_model import new_layout,grid_panels
    if not graphs or len(graphs)>24:
        raise ValueError("Layout requires 1–24 graphs")
    objects = []
    panels = []
    for i,path in enumerate(graphs,1):
        doc = load(Path(path)/"project"/"figure-studio.json")["data"]
        validate_links(doc)
        data,a,g = deepcopy(doc["objects"])
        if (data["kind"],a["kind"],g["kind"])!=("table","analysis","graph"):
            raise ValueError("请选择单图 GraphObject")
        same = next((v for v in objects if v["kind"]=="table" and v["id"]==data["id"]),None)
        if same is None:
            data["name"] = f"Table {i}"
            objects.append(data)
        elif dict(data,name=same["name"])!=same:
            raise ValueError("同一数据源出现不同版本")
        signature = (a["source"],a.get("plan"),a["error"])
        prior = next((v for v in objects if v["kind"]=="analysis" and
                      (v["source"],v.get("plan"),v["error"])==signature and
                      v.get("snapshot")==a.get("snapshot") and v.get("extensions")==a.get("extensions")),None)
        if prior is None:
            a.update(id=str(uuid4()),name=f"Analysis {i}")
            objects.append(a)
        else:
            a = prior
        g.update(id=str(uuid4()),name=f"Graph {i}",source=a["id"])
        objects.append(g)
        panels.append(dict(graph=g["id"],x=0,y=0,w=width,h=height))
    page = dict(new_layout(),kind="layout",id=str(uuid4()),name="Layout 1",panels=panels,
                width=width,height=height,uniform=uniform or {},dpi=dpi)
    if boxes is None:
        page["panels"] = grid_panels(page,min(columns,len(panels)))
    else:
        if len(boxes)!=len(panels):
            raise ValueError("每张图需要一个 [x,y,w,h] 毫米矩形")
        for panel,(x,y,w,h) in zip(panels,boxes):
            panel.update(x=x,y=y,w=w,h=h)
    objects.append(page)
    data = dict(objects=objects,draft="")
    validate_links(data)
    with output(dest) as folder:
        project = folder/"project"
        project.mkdir()
        path = project/"figure-studio.json"
        dump(path,dict(format="figure-studio/2",id=str(uuid4()),version=str(uuid4()),data=data))
        if path.stat().st_size>64*1024*1024:
            raise ValueError("Layout 项目超过 64 MiB")
        dump(folder/"layout.json",page)
    return Path(dest)
