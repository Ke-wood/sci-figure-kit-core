"""Project-local data -> analysis -> graph links. No desktop state or global cache."""
from copy import deepcopy
from sheet_formats import check_grid, descriptive, FORMATS
from methods import upstream_ids,binding,EXPRESSION,validate_plan, METHODS, ADJUST, COMPARE
from graph_style import validate_style
from layout_model import new_layout,validate_layout
import math
import statistics
from uuid import uuid4, UUID

PARENT = {"analysis": "table", "graph": "analysis","adjustment":"analysis"}
ERRORS = ("SD", "SEM", "IQR")
STYLES = ("dot", "bar", "box", "violin", "raincloud")


def validate_links(data):
    if (not isinstance(data, dict) or set(data) != {"objects", "draft"} or
            not isinstance(data["draft"], str) or not isinstance(data["objects"], list)):
        raise ValueError("项目对象格式无效")
    ids, names = {}, set()
    required = {"table": {"rows"}, "analysis": {"source","error"}, "adjustment":{"source","correction"},
                "graph": {"source","points","style"}, "layout":set(new_layout())}
    for obj in data["objects"]:
        if not isinstance(obj, dict) or obj.get("kind") not in tuple(required):
            raise ValueError("项目对象类型无效")
        kind = obj["kind"]
        extras = {"layout","headers"} if kind=="table" and "layout" in obj else set()
        if kind=="layout" and "annotations" in obj:
            extras = {"annotations"}
        if kind=="graph" and "appearance" in obj:
            extras = {"appearance"}
            validate_style(obj["appearance"])
        if kind=="analysis" and "plan" in obj:
            extras = {"plan"}
            if "snapshot" in obj:
                extras.add("snapshot")
            validate_plan(obj["plan"])
        if kind in ("graph","analysis") and "extensions" in obj:
            from extensions import validate_trace
            validate_trace(obj["extensions"])
            extras.add("extensions")
        if set(obj) != {"id", "kind", "name"} | required[kind] | extras:
            raise ValueError("项目对象字段无效")
        uid, name = obj["id"], obj["name"]
        if not isinstance(uid,str) or str(UUID(uid)) != uid or uid in ids:
            raise ValueError("对象标识无效或重复")
        if (not isinstance(name,str) or not name or name.strip() != name or
                not name.isprintable() or len(name) > 80 or name.casefold() in names):
            raise ValueError("名称应为项目内唯一的 1 至 80 个可见字符")
        names.add(name.casefold())
        ids[uid] = kind
        if kind == "table":
            check_grid(obj)
        elif kind == "analysis" and (obj["error"] not in ERRORS if "plan" not in obj
                                     else obj["error"] != obj["plan"]["interval"]):
            raise ValueError("分析方法无效")
        elif kind == "graph" and (type(obj["points"]) is not bool or obj["style"] not in STYLES):
            raise ValueError("图形设置无效")
    if "table" not in ids.values():
        raise ValueError("项目至少保留一张数据表")
    by_id = {v["id"]:v for v in data["objects"]}
    for obj in data["objects"]:
        if obj["kind"]=="layout":
            validate_layout(obj,ids)
        if obj["kind"] in PARENT:
            source = obj["source"]
            if not isinstance(source,str) or ids.get(source) != PARENT[obj["kind"]]:
                raise ValueError(f"{obj['name']} 的来源缺失或类型不符")
            if obj["kind"]=="adjustment" and (obj["correction"] not in ADJUST or
                    by_id[source].get("plan",{}).get("method") not in COMPARE):
                raise ValueError("下游校正依赖两两比较，请先更改其来源或移除引用")
            if "design" in obj.get("plan",{}):
                info = by_id.get(obj["plan"]["design"]["sheet"],{})
                if info.get("layout")!="SampleInfo":
                    raise ValueError("差异分析缺少关联的 SampleInfo")
            for key in upstream_ids(obj.get("plan",{})):
                upstream = by_id.get(key,{})
                if upstream.get("source")!=source or upstream.get("plan",{}).get("method") not in EXPRESSION:
                    raise ValueError("下游分析依赖同表的差异结果，请先处理下游引用")
            if "plan" in obj and by_id[source].get("layout","Long") not in METHODS[obj["plan"]["method"]][1]:
                raise ValueError("此来源表结构不适用于当前分析")


def upgrade(data):
    if "objects" in data:
        validate_links(data)
        return deepcopy(data)
    table, analysis, graph = [str(uuid4()) for _ in range(3)]
    result = dict(draft=data["draft"], objects=[
        dict(id=table, name="Data 1", kind="table", rows=deepcopy(data["rows"])),
        dict(id=graph, name="Graph 1", kind="graph", source=analysis, points=data["points"], style="dot"),
        dict(id=analysis, name="Summary", kind="analysis", source=table, error=data["error"])])
    validate_links(result)
    return result


def summarize(rows, error):
    if error not in ERRORS:
        raise ValueError("未知统计方式")
    groups = {}
    for i, (name, raw) in enumerate(rows, 1):
        if not name.strip() and not raw.strip():
            continue
        try:
            value = float(raw)
            if not name.strip() or not math.isfinite(value) or abs(value) > 1e100 or 0 < abs(value) < 1e-100:
                raise ValueError
        except ValueError:
            raise ValueError(f"请检查第 {i} 行的组名与数值") from None
        groups.setdefault(name.strip(), []).append(value)
    if not groups:
        raise ValueError("请先在来源表填写组名和数值")
    result = []
    for name, values in groups.items():
        n = len(values)
        if n < 2:
            raise ValueError(f"{name} 只有一次观测，无法估计误差或四分位数")
        if error == "IQR":
            q1, median, q3 = statistics.quantiles(values, method="inclusive")
            result.append((name, values, median, (q1, q3)))
        else:
            sd = statistics.stdev(values)
            result.append((name, values, statistics.mean(values), sd if error == "SD" else sd/math.sqrt(n)))
    return result


def interval(m, spread):
    return spread if isinstance(spread, tuple) else (m-spread, m+spread)


def linked_sample():
    """Synthetic project showing both shared and independent analyses."""
    values = [10,12,11,13,14,17,15,18,21,19,23,20]
    rows = [[("Control","Low","High")[i//4],str(v)] for i,v in enumerate(values)]
    book = Book(dict(rows=rows,error="SD",points=True,draft=""))
    table, graph, summary = book.items
    book.change(table,name="Exposure")
    book.change(summary,name="Exposure mean")
    book.change(graph,name="Dot plot")
    bar = book.copy(graph,"Bar plot")
    book.change(bar,style="bar")
    recovery = book.copy(table,"Recovery")
    book.change(recovery,rows=[[group,f"{float(raw)*0.7:.1f}"] for group,raw in rows])
    median = book.create("analysis","Recovery median",recovery,"IQR")
    book.create("graph","Recovery plot",median)
    return book.export("")


class Book:
    def __init__(self, data):
        current = upgrade(data)
        self.items = {obj["id"]:obj for obj in current["objects"]}
        for obj in self.items.values():
            obj.pop("snapshot",None)
        self.cache = {}
        self.versions = {}

    def export(self, draft):
        return dict(objects=deepcopy(list(self.items.values())), draft=draft)

    def children(self, uid):
        return [key for key, item in self.items.items() if item.get("source") == uid]

    def layouts_for(self, uid):
        return [key for key,item in self.items.items() if item["kind"]=="layout"
                and any(panel["graph"]==uid for panel in item["panels"])]

    def lineage(self, uid):
        chain = [uid]
        while "source" in self.items[chain[0]]:
            chain.insert(0,self.items[chain[0]]["source"])
        return chain

    def models_for(self,uid):
        return [k for k,obj in self.items.items()
                if obj.get("plan",{}).get("design",{}).get("sheet")==uid]

    def pathways_for(self,uid):
        return [k for k,obj in self.items.items()
                if uid in upstream_ids(obj.get("plan",{}))]

    def affected(self, uid, seen=None):
        if seen is None:
            seen = set()
        if uid in seen:
            return
        seen.add(uid)
        yield uid
        for child in self.children(uid):
            if self.items[uid]["kind"]=="table" and binding(self.items[child].get("plan",{})):
                continue
            yield from self.affected(child,seen)
        for child in self.pathways_for(uid)+self.models_for(uid):
            yield from self.affected(child,seen)

    def result(self, uid):
        analysis = self.items[uid]
        if analysis["kind"] != "analysis" or "plan" in analysis:
            raise ValueError("只可计算分析对象")
        if uid not in self.cache:
            try:
                groups = summarize(descriptive(self.items[analysis["source"]]), analysis["error"])
                self.cache[uid] = (groups, "")
            except ValueError as exc:
                self.cache[uid] = ([], str(exc))
        return self.cache[uid]

    def put(self, item):
        uid = item["id"]
        candidate = {**self.items, uid:item}
        validate_links(dict(objects=list(candidate.values()), draft=""))
        previous = self.items.get(uid)
        self.items[uid] = item
        if previous is None or any(item.get(k) != previous.get(k) for k in ("rows","headers","layout","error","source","plan")):
            for key in self.affected(uid):
                self.cache.pop(key, None)
                self.versions[key] = self.versions.get(key,0)+1
        return uid

    def analysis(self,source,name,plan,uid=None):
        same = uid and self.items[uid].get("plan")==plan and self.items[uid]["source"]==source
        result = self.put(dict(id=uid or str(uuid4()),name=name.strip(),kind="analysis",
                               source=source,plan=plan,error=plan["interval"]))
        if same:
            # A fresh fit can change even with the same plan (e.g. updated R packages).
            for dep in self.pathways_for(uid):
                for key in self.affected(dep):
                    self.versions[key] = self.versions.get(key,0)+1
        return result

    def sheet(self,name,kind):
        cols = FORMATS[kind][0].copy()
        return self.put(dict(id=str(uuid4()), name=name.strip(), kind="table", layout=kind,
                             headers=cols, rows=[[""]*len(cols) for _ in range(12)]))

    def create(self, kind, name, source=None, error="SD"):
        item = dict(id=str(uuid4()), kind=kind, name=name.strip())
        if kind == "table":
            item.update(rows=[["",""] for _ in range(12)])
        elif kind == "analysis":
            item.update(source=source, error=error)
        elif kind == "graph":
            item.update(source=source, points=True, style="dot")
        elif kind == "layout":
            item.update(new_layout())
        elif kind == "adjustment":
            item.update(source=source,correction=ADJUST[0])
        return self.put(item)

    def copy(self, uid, name):
        return self.put(dict(deepcopy(self.items[uid]), id=str(uuid4()), name=name.strip()))

    def copy_branch(self, uid, name):
        """Duplicate a source and its dependents together, without changing external sources."""
        new_ids = {key:str(uuid4()) for key in self.affected(uid)}
        used = {item["name"].casefold() for item in self.items.values()}
        copies = {}
        for key, new in new_ids.items():
            item = deepcopy(self.items[key])
            item["id"] = new
            if key == uid:
                item["name"] = name.strip()
            else:
                item["source"] = new_ids.get(item["source"],item["source"])
                if "design" in item.get("plan",{}):
                    spec = item["plan"]["design"]
                    spec["sheet"] = new_ids.get(spec["sheet"],spec["sheet"])
                if binding(item.get("plan",{})):
                    info = binding(item["plan"])
                    if "sources" in info:
                        info["sources"] = [new_ids.get(u,u) for u in info["sources"]]
                    else:
                        info["upstream"] = new_ids[info["upstream"]]
                base = item["name"][:65]
                index = 1
                while f"{base} 副本 {index}".casefold() in used:
                    index += 1
                item["name"] = f"{base} 副本 {index}"
            used.add(item["name"].casefold())
            copies[new] = item
        validate_links(dict(objects=[*self.items.values(), *copies.values()],draft=""))
        self.items.update(copies)
        return new_ids[uid]

    def change(self, uid, **fields):
        if {"id","kind"} & fields.keys():
            raise ValueError("不能修改对象标识或类型")
        return self.put({**self.items[uid], **fields})

    def remove(self, uid):
        refs = [self.items[key]["name"] for key in self.children(uid)+self.layouts_for(uid)+self.pathways_for(uid)+self.models_for(uid)]
        if refs:
            raise ValueError("请先改接或移除下游引用：" + "、".join(refs))
        remaining = [v for k,v in self.items.items() if k != uid]
        validate_links(dict(objects=remaining, draft=""))
        del self.items[uid]
        self.cache.pop(uid,None)
