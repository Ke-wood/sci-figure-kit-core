"""Stage project-local AI edits against a private Book. Keep statistics and selection intact."""
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from types import SimpleNamespace

from collaboration import candidate
from extensions import require
from linked import Book,validate_links

RULES = """
用户明确要求跨图或连续编辑时，可一次提议一个批次：
{"op":"batch","steps":[{"target":"对象ID","command":{"op":"graph","style":{"theme":"muted"}}}]}。
target 仅可用上下文 canvases 内的 ID。每步仅允许 graph 或 layout，最多 24 步。
相同对象的修改按顺序叠加。跨对象修改需用户确认。无法识别目标时先询问。
"""


def canvases(doc):
    return [{k:o[k] for k in ("id","name","kind","source") if k in o}
            for o in doc.book.items.values() if o["kind"] in ("graph","layout")]


def fingerprint(doc):
    snapshots = {k:getattr(page,"snapshot",None) and page.snapshot.get("sha256")
                 for k,page in doc.pages.items() if doc.book.items[k]["kind"]=="analysis"}
    payload = json.dumps([doc.book.items,snapshots],sort_keys=True,ensure_ascii=False)
    return sha256(payload.encode()).hexdigest()


def summary(value):
    if isinstance(value,(dict,list)):
        return f"{len(value)} 项"
    return str(value)[:100]


def differences(old,new,path=""):
    if old==new:
        return
    if old is None and isinstance(new,dict):
        old = {}
    if new is None and isinstance(old,dict):
        new = {}
    if isinstance(old,dict) and isinstance(new,dict):
        for k in sorted(old.keys()|new.keys()):
            yield from differences(old.get(k),new.get(k),f"{path}.{k}" if path else k)
    elif isinstance(old,list) and isinstance(new,list) and len(old)==len(new) and len(old)<=128:
        for i,(a,b) in enumerate(zip(old,new)):
            yield from differences(a,b,f"{path}[{i}]")
    elif path.endswith((".svg",".png")):
        yield dict(field=path,before="原图层",after="内容已修改")
    else:
        yield dict(field=path,before=summary(old),after=summary(new))


def describe(before,after,items):
    from graph_style import defaults
    from itertools import islice
    output = []
    for uid,new in after.items():
        old = before[uid]
        if new["kind"]=="graph" and ("appearance" in old)!=("appearance" in new):
            style = defaults(items[new["source"]].get("plan",{}))
            if "appearance" not in old:
                old = dict(old,appearance=style)
            else:
                new = dict(new,appearance=style)
        output.append(dict(id=uid,name=new["name"],kind=new["kind"],
                           changes=list(islice(differences(old,new),80))))
    return output


def stage(doc,cmd):
    require(set(cmd)=={"op","steps"} and cmd["op"]=="batch" and isinstance(cmd["steps"],list)
            and 1<=len(cmd["steps"])<=24,"批次需要 1 至 24 个画布操作")
    book = Book(doc.book.export(""))
    proxy = SimpleNamespace(book=book,pages=doc.pages)
    targets = {}
    for i,step in enumerate(cmd["steps"],1):
        try:
            require(isinstance(step,dict) and set(step)=={"target","command"},"请指定目标 ID 与操作")
            uid = step["target"]
            require(isinstance(uid,str) and uid in book.items and book.items[uid]["kind"] in ("graph","layout"),
                    "请选择当前项目中的图形或 Layout")
            proxy.current = uid
            item = candidate(proxy,step["command"])
            book.items[uid] = item
            targets[uid] = item
        except ValueError as exc:
            raise ValueError(f"第 {i} 步 · {exc}") from exc
    after = {uid:o for uid,o in targets.items() if doc.book.items[uid]!=o}
    require(after,"没有变化")
    before = {uid:deepcopy(doc.book.items[uid]) for uid in after}
    return dict(before=before,after=after,count=len(cmd["steps"]),base=fingerprint(doc),
                diff=describe(before,after,doc.book.items))


def publish(doc,updates,histories=None):
    old = doc.book.items
    new = {**old,**deepcopy(updates)}
    validate_links(dict(objects=list(new.values()),draft=""))
    require(not any(getattr(getattr(p,"job",None),"exporting",False) for p in doc.pages.values()),
            "请等待版面导出完成")
    def refresh():
        doc.redraw(updates)
        for uid in updates:
            if doc.book.items[uid]["kind"]=="layout":
                doc.pages[uid].invalidate()
        doc.refresh()
    from graph_history import GraphHistory
    previous = {}
    for uid,item in updates.items():
        page = doc.pages[uid]
        if item["kind"]=="graph":
            previous[uid] = page.history
            page.history = histories[uid] if histories else GraphHistory()
        else:
            previous[uid] = (page.undo_stack,page.redo_stack)
            page.undo_stack,page.redo_stack = histories[uid] if histories else ([],[])
    doc.book.items = new
    try:
        refresh()
    except Exception:
        doc.book.items = old
        for uid,item in updates.items():
            page = doc.pages[uid]
            if item["kind"]=="graph":
                page.history = previous[uid]
            else:
                page.undo_stack,page.redo_stack = previous[uid]
        refresh()
        raise
    doc.mark()
    return previous


class Journal:
    """Session-local, bounded changes. Never write titles or selected data to disk."""
    def __init__(self):
        self.events = []
        self.done = []
        self.future = []

    def log(self,source,op,targets,count=1):
        self.events.insert(0,dict(time=datetime.now().strftime("%H:%M:%S"),source=source,
                                  op=op,targets=targets,count=count))
        del self.events[100:]

    def apply(self,doc,plan,source):
        require(plan["base"]==fingerprint(doc),"项目已变化，请重新预览")
        histories = publish(doc,plan["after"])
        self.done.append(dict(plan,end=fingerprint(doc),histories=histories))
        del self.done[:-12]
        self.future.clear()
        self.log(source,"batch",list(plan["after"]),plan["count"])

    def check(self,doc,redo=False):
        stack = self.future if redo else self.done
        require(stack,"没有可恢复的批次")
        entry = stack[-1]
        require(entry["base" if redo else "end"]==fingerprint(doc),
                "项目或分析结果已有其他修改，不能覆盖。请先撤销后续修改。")
        return entry

    def travel(self,doc,source,redo=False):
        entry = self.check(doc,redo)
        src,dst = (self.future,self.done) if redo else (self.done,self.future)
        updates = entry["after" if redo else "before"]
        entry["histories"] = publish(doc,updates,entry["histories"])
        dst.append(src.pop())
        self.log(source,"redo_batch" if redo else "undo_batch",list(updates),entry["count"])
