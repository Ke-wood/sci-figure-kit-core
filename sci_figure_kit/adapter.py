"""Versioned JSON adapter. Only SDK callers can supply executable renderers."""
from pathlib import Path
import json
import os
import sys
import subprocess
import tempfile
import shutil
import importlib.util

from . import CORE
import operations as op
from sheet_formats import FORMATS
from methods import prepare_input
from linked import validate_links
from graph_style import THEMES
from press import PROFILES,folder
from receipts import restore,FILES
from hybrid import TYPES,import_layer
from svg_model import svg_elements,edit_svg,export_svg
from composition import default_group,split
from domain_core import TOOLS,execute
import extensions as ext

VERSION = "sci-figure/adapter/1"
ACTIONS = {
    "discover":[],"remix":["source","graph","dest"],"svg":["source","dest"],
    "extend":["source","dest","extension","unit"], "inspect":["source"], "table":["source","dest"],
    "analyze":["source","dest","method","unit"],"analyze_request":["source","dest"],
    "graph":["source","dest"],"intervals":["source","dest"],
    "layout":["graphs","dest"],"export_layout":["source","dest"],
    "project_result":["source","dest","analysis"],"domain":["source","dest","method"]
}


def revision(path):
    git = path/".git"
    try:
        head = (git/"HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head
        return (git/head[5:]).read_text().strip()
    except OSError:
        return None


def qt_python():
    override = os.environ.get("SCI_FIG_QT_PYTHON")
    if override:
        return Path(override)
    for name in ("p2-qt","p25-clean-desktop"):
        p = CORE.parent.parent/"runtime"/name/"Scripts/python.exe"
        if p.is_file():
            return p
    if importlib.util.find_spec("PySide6"):
        return Path(sys.executable)
    raise ValueError("Layout 导出需设置 SCI_FIG_QT_PYTHON")


def discover(method=None):
    caps = op.capabilities()
    if method:
        if method not in caps:
            raise ValueError("未知方法")
        entry = caps[method]
        return dict(method=method,**entry,columns={k:FORMATS[k] for k in entry["layouts"]})
    from mod_inventory import inventory,vendor_file
    try:
        mods = {k:v for k,v,*_ in inventory(folder,vendor_file())}
    except (OSError,ValueError) as exc:
        mods = {"error":str(exc)}
    return dict(version=VERSION,live=dict(protocol="sfk/live/1",commands=["state","canvas","elements","preview","review","apply","history"],
                operations=["analyze","new_graph","graph","layout","undo","redo","batch","undo_batch","redo_batch","workflow"],
                review_only=["workflow"]),extensions=ext.discover(),core=revision(CORE),mods_revision=revision(folder.parent),
                methods=caps,domains={k:dict(mod=v[0],name=v[1],csv=v[2],note=v[3]) for k,v in TOOLS.items()},
                actions=ACTIONS,mods=mods,profiles=list(PROFILES),themes=list(THEMES),
                hybrid=list(TYPES),custom="SVG vector layers, Python SDK callable or PNG fallback",
                python=sys.executable,core_path=str(CORE),mods_path=str(folder))


def read_table(source,layout):
    if isinstance(source,dict):
        return source
    path = Path(source)
    if path.is_dir():
        path = path/"table.json"
    return op.load(path) if path.suffix.lower()==".json" else op.from_csv(path,layout)


def read_project(source):
    path = Path(source)
    if path.is_dir():
        path = path/"figure-studio.json"
    if path.is_symlink() or path.stat().st_size>64*1024*1024:
        raise ValueError("无效项目文件")
    doc = op.load(path)
    if doc.get("format")!="figure-studio/2":
        raise ValueError("需要 Figure Studio v2 项目")
    validate_links(doc["data"])
    return doc["data"]


def from_project(source,dest,analysis):
    objects = read_project(source)["objects"]
    items = {o["id"]:o for o in objects}
    matches = [o for o in objects if o["kind"]=="analysis" and analysis in (o["id"],o["name"])]
    if len(matches)!=1:
        raise ValueError("请指定唯一分析 ID")
    obj = matches[0]
    data = items[obj["source"]]
    if "plan" not in obj:
        return op.analyze(data,dest,"describe","descriptive only",interval=obj["error"],_trace=obj.get("extensions"))
    if not obj.get("snapshot"):
        raise ValueError("分析结果过期或缺失，需要先在工作台计算")
    plan = obj["plan"]
    req = prepare_input(data,plan,items=items)
    with op.output(dest) as root:
        restore(obj["snapshot"],req,data["id"],root)
        for name in FILES[6:]:
            (root/name).unlink()
        op.seal(root,data,plan,FILES[:6],obj.get("extensions"))
    return Path(dest)


def graph_intervals(source,dest,**kwargs):
    """Adapt supplied bounds without any model fitting, p-values or recomputation."""
    data = read_table(source,"Intervals")
    with tempfile.TemporaryDirectory() as tmp:
        frozen = op.analyze(data,Path(tmp)/"bounds","intervals","provided estimates")
        return op.graph(frozen,dest,**kwargs)


def render_layout(source,dest,formats=("pdf","svg","png"),page=None):
    if not formats or any(e not in ("pdf","png","svg") for e in formats):
        raise ValueError("导出格式仅支持 pdf、svg、png")
    source = Path(source)
    if (source/"project"/"figure-studio.json").exists():
        source = source/"project"
    read_project(source)
    with op.output(dest) as root:
        cmd = [str(qt_python()),"-I","-X","utf8",str(CORE/"desktop"/"export_page.py"),
               str(source.absolute()),str(root),json.dumps(list(formats)),page or ""]
        env = dict(os.environ,SCI_FIG_PYTHON=sys.executable,QT_QPA_PLATFORM="offscreen")
        result = subprocess.run(cmd,env=env,capture_output=True,timeout=600)
        if result.returncode:
            raise RuntimeError(result.stderr.decode("utf8","replace")[-1200:])
    return Path(dest)


def inspect(source):
    p = Path(source)
    if p.suffix.lower()==".svg" and p.is_file():
        return dict(type="SVG",elements=svg_elements(import_layer(p)))
    if (p/"result.json").exists():
        return dict(type="AnalysisResult",plan=op.verify(p),verified=True,
                    extensions=op.load(p/"result.json").get("extensions",[]))
    if (p/"graph.json").exists():
        meta = op.load(p/"graph.json")
        return dict(type=meta["schema"],view=meta.get("view"),warning=meta.get("warning"),
                    extensions=meta.get("extensions",[]),
                    checks=op.load(p/"proof.json") if (p/"proof.json").exists() else [])
    if (p/"table.json").is_file():
        obj = op.load(p/"table.json")
        validate_links(dict(objects=[obj],draft=""))
        return dict(type="DataTable",layout=obj["layout"],columns=obj["headers"],rows=len(obj["rows"]))
    doc = read_project(p/"project" if (p/"project"/"figure-studio.json").is_file() else p)
    return dict(type="Project",objects=[{k:v for k,v in o.items() if k in ("id","kind","name","source","extensions")}
                                        for o in doc["objects"]])


def dispatch(request):
    if not isinstance(request,dict) or request.get("schema",VERSION)!=VERSION:
        raise ValueError("不支持的请求版本")
    action = request.get("action")
    if action not in ACTIONS:
        raise ValueError("未知操作")
    for k in ACTIONS[action]:
        if k not in request:
            raise ValueError("缺少参数 "+k)
    common = {"schema","action",*ACTIONS[action]}
    optional = dict(remix=["extensions","layers","edits"],svg=["edits"],extend=["layout"],discover=["method"],table=["layout"],analyze=["layout","options"],
                    graph=["layout","style","view","layers","points","project","split","extensions","imports"],
                    intervals=["style","layers","project"],layout=["options"],export_layout=["formats","page"])
    if set(request)-common-set(optional.get(action,[])):
        raise ValueError("未识别的参数 "+str(set(request)-common-set(optional.get(action,[]))))
    source = request.get("source")
    method = request.get("method")
    if action=="discover":
        return discover(method)
    if action=="inspect":
        return inspect(source)
    dest = Path(request["dest"])
    layout = request.get("layout","Long")
    options = request.get("options",{})
    if action=="table":
        data = read_table(source,layout)
        validate_links(dict(objects=[data],draft=""))
        with op.output(dest) as root:
            op.dump(root/"table.json",data)
    elif action=="extend":
        extension_analysis(read_table(source,layout),dest,request["extension"],request["unit"])
    elif action=="remix":
        remix(source,dest,request["graph"],request.get("extensions"),request.get("layers"),request.get("edits"))
    elif action=="svg":
        item = import_layer(source)
        if item["kind"]!="svg":
            raise ValueError("需要 SVG 文件")
        apply_edits([item],request.get("edits",[]))
        with op.output(dest) as root:
            (root/"figure.svg").write_bytes(export_svg(item))
    elif action=="analyze":
        op.analyze(read_table(source,layout),dest,method,request["unit"],**options)
    elif action=="analyze_request":
        op.analyze_request(source if isinstance(source,dict) else op.load(source),dest)
    elif action=="graph":
        frozen = isinstance(source,str) and (Path(source)/"result.json").is_file()
        data = Path(source) if frozen else read_table(source,layout)
        kwargs = {k:request[k] for k in ("view","style","layers","points","project","extensions") if k in request}
        if "imports" in request:
            kwargs["layers"] = [*kwargs.get("layers",[]),*imports(request["imports"])]
        if request.get("split"):
            if request["split"] not in ("left","right"):
                raise ValueError("split 必须为 left 或 right")
            if frozen:
                if op.verify(data)["method"]!="describe":
                    raise ValueError("镜像预设需要描述图")
                groups = op.load(data/"analysis.json")["groups"]
            else:
                groups = op.summarize(op.descriptive(data),"SD")
            kwargs.setdefault("view","raincloud")
            from copy import deepcopy
            style = kwargs["style"] = deepcopy(kwargs.get("style",{}))
            style.setdefault("fine",{}).setdefault("composition",dict(groups={
                n:split(default_group(n),request["split"]=="right") for n,*_ in groups}))
        op.graph(data,dest,**kwargs)
    elif action=="intervals":
        graph_intervals(source,dest,**{k:request[k] for k in ("style","layers","project") if k in request})
    elif action=="layout":
        op.layout(request["graphs"],dest,**options)
    elif action=="export_layout":
        render_layout(source,dest,request.get("formats",["pdf","svg","png"]),request.get("page"))
    elif action=="project_result":
        from_project(source,dest,request["analysis"])
    elif action=="domain":
        if method not in TOOLS:
            raise ValueError("未知领域方法")
        with op.output(dest) as root:
            shutil.copyfile(source,root/"input.csv")
            execute(method,root)
    return dict(action=action,dest=str(dest.absolute()),files=sorted(p.name for p in dest.iterdir()))


def extension_analysis(data,dest,step,unit):
    plan,stamp = ext.analyze_plan(ext.discover()["entries"],step,unit)
    method = plan.pop("method")
    plan.pop("unit")
    if method=="describe":
        plan.pop("annotation")
    return op.analyze(data,dest,method,unit,_trace=[stamp],**plan)


def imports(specs):
    if not isinstance(specs,list) or len(specs)>128:
        raise ValueError("请选择本地 SVG 或 PNG")
    return [import_layer(s) if isinstance(s,str) else import_layer(s["source"],**s.get("options",{})) for s in specs]


def apply_edits(layers,edits):
    if not isinstance(edits,list) or len(edits)>128:
        raise ValueError("SVG 编辑操作数量无效")
    for change in edits:
        idx = change.get("layer",0)
        if type(idx)!=int or not 0<=idx<len(layers) or layers[idx]["kind"]!="svg":
            raise ValueError("找不到 SVG 图层")
        updated = edit_svg(layers[idx],change["ids"],change.get("action","set"),**change.get("changes",{}))
        layers[idx].update(updated)


def remix(source,dest,graph,steps=None,layers=None,edits=None):
    """Save an independent editable project, preserving all source and layout IDs."""
    from uuid import uuid4
    source = Path(source)
    doc = read_project(source/"project" if (source/"project"/"figure-studio.json").exists() else source)
    items = {o["id"]:o for o in doc["objects"]}
    targets = [o for o in doc["objects"] if o["kind"]=="graph" and graph in (o["id"],o["name"])]
    if len(targets)!=1:
        raise ValueError("请指定唯一图形 ID")
    obj = targets[0]
    analysis = items[obj["source"]]
    table = items[analysis["source"]]
    if not (steps or layers or edits):
        raise ValueError("请选择 Mod 或图层操作")
    if layers or edits:
        from graph_style import defaults
        style = obj.setdefault("appearance",defaults(analysis.get("plan",{})))
        stack = style.setdefault("fine",{}).setdefault("hybrid",[])
        stack.extend(imports(layers or []))
        apply_edits(stack,edits or [])
    if steps:
        obj.update(ext.compose(ext.discover()["entries"],steps,obj,analysis.get("plan",{}),table))
    validate_links(doc)
    with op.output(dest) as root:
        target = root/"figure-studio.json"
        op.dump(target,dict(format="figure-studio/2",id=str(uuid4()),version=str(uuid4()),data=doc))
        if target.stat().st_size>64*1024*1024:
            raise ValueError("项目超过 64 MiB")
    return Path(dest)
