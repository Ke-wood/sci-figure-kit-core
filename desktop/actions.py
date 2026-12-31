"""An allowlist shared by local previews and assistant suggestions."""
import hashlib
import json
from linked import Book, ERRORS, STYLES
from methods import METHODS
from sheet_formats import layout

MARKER = "@@ACTION"
RULES = """
如有适用操作，在解释后另起最后一行，写 @@ACTION 后跟一个 JSON 对象。只允许下列操作。
只针对当前对象，不填写项目对象 ID、命令、脚本或路径。SVG 元素与 Mod 可用上下文给出的 ID。只有明确要求修改时才提议操作。
对可编辑描述图修改点或柱图 {"op":"style","style":"bar","points":true}，style 取 dot 或 bar。
重命名 {"op":"rename","name":"新名称"} 或复制 {"op":"copy","name":"副本名"}。
从来源表创建一份独立描述分析和图 {"op":"describe","name":"新分析名","error":"SD","style":"dot","points":true}，error 允许 SD、SEM、IQR。
选择推断分析 {"op":"analyze","method":"welch"}，只预填方法，用户在 Analyze 窗口核实设计。
没有合适操作时不写标记。推断结果图可以用 graph 修改外观，不得更改数据或统计定义。"""
import collaboration
RULES += collaboration.RULES


def stamp(doc):
    body=json.dumps(doc.book.items,sort_keys=True,ensure_ascii=False).encode("utf8")
    return (id(doc.book),doc.current,hashlib.sha256(body).hexdigest(),
            json.dumps(collaboration.selection(doc),sort_keys=True) if hasattr(doc,"pages") else None,
            getattr(getattr(getattr(doc,"chat",None),"bridge",None),"generation",0))


def context(doc,summary=False):
    chain=doc.book.lineage(doc.current)
    items=doc.book.items
    table=items[chain[0]]
    if table["kind"]=="layout":
        return dict(object="layout",panels=len(table["panels"]),width_mm=table["width"],height_mm=table["height"])
    result=dict(object=items[doc.current]["kind"],layout=layout(table),
                columns=len(table["rows"][0]),
                rows=sum(any(v.strip() for v in row) for row in table["rows"]),
                methods={key:title for key,(title,formats,_) in METHODS.items()
                         if key!="describe" and layout(table) in formats})
    if len(chain)==1 and doc.table.surface().selectedRanges():
        r=doc.table.surface().selectedRanges()[0]
        if doc.table.surface() is not doc.table:
            result["selection_view"]="replicate subcolumns"
            result["replicates_per_group"]=doc.table.inline.n
        result["selection_bounds"]=[r.topRow()+1,r.leftColumn()+1,r.bottomRow()+1,r.rightColumn()+1]
    if len(chain)>1:
        analysis=items[chain[1]]
        result.update(method=analysis.get("plan",{}).get("method","describe"),error=analysis["error"])
        if summary:
            report=doc.pages[chain[1]]
            if "plan" in analysis:
                result["results"]={k:rows[:13] for k,rows in report.tables.items()}
            else:
                result["results"]=report.rows[:13]
    if result["object"]=="graph":
        result["editable"]=result["method"]=="describe"
        if result["editable"]:
            result.update(style=items[doc.current]["style"],points=items[doc.current]["points"])
    return result


def parse(answer):
    if MARKER not in answer:
        return None
    if answer.count(MARKER)!=1:
        raise ValueError("一次只接受一个建议")
    try:
        obj=json.loads(answer.rsplit(MARKER,1)[1].strip())
    except (ValueError,RecursionError) as exc:
        raise ValueError("建议不是有效 JSON") from exc
    if not isinstance(obj,dict):
        raise ValueError("建议格式无效")
    return obj


def prepare(doc,cmd):
    allowed={"style":{"style","points"},"rename":{"name"},"copy":{"name"},
             "describe":{"name","error","style","points"},"analyze":{"method"}}
    op=cmd.get("op")
    if op=="workflow":
        from workflow import preview
        return preview(doc,cmd)
    if op=="batch":
        from batch_edit import stage
        batch = stage(doc,cmd)
        return dict(op=op,stamp=stamp(doc),batch=batch,plot=None,desc=f"批量编辑 {len(batch['diff'])} 个对象")
    if op in ("graph","layout"):
        item = collaboration.candidate(doc,cmd)
        details = json.dumps({k:v for k,v in cmd.items() if k!="op"},ensure_ascii=False,indent=2)
        if len(details)>1200:
            raise ValueError("修改过多，请分步操作")
        return dict(op=op,stamp=stamp(doc),item=item,plot=None,desc="仅编辑当前画布 · "+item["name"]+"\n"+details)
    if not isinstance(op,str) or op not in allowed or set(cmd)!={"op"}|allowed[op]:
        raise ValueError("未授权的操作或额外字段")
    if "name" in cmd and not isinstance(cmd["name"],str):
        raise ValueError("名称格式无效")
    if op in ("style","describe") and (cmd["style"] not in STYLES or type(cmd["points"]) is not bool):
        raise ValueError("图形参数无效")
    uid=doc.current
    book=Book(doc.book.export(""))
    obj=book.items[uid]
    if obj["kind"]=="layout" and op not in ("copy","rename"):
        raise ValueError("请先选择数据表或图形")
    table=book.lineage(uid)[0]
    target=uid
    if op=="style":
        if obj["kind"]!="graph" or "plan" in book.items[obj["source"]]:
            raise ValueError("请先选中可编辑的描述统计图")
        book.change(uid,style=cmd["style"],points=cmd["points"])
        desc="仅修改当前图形，保留误差和统计结果"
    elif op=="rename":
        book.change(uid,name=cmd["name"].strip())
        desc=f"重命名 {obj['name']} → {book.items[uid]['name']}"
    elif op=="copy":
        target=book.copy(uid,cmd["name"])
        desc=f"复制 {obj['name']} → {book.items[target]['name']}，保留来源关系"
    elif op=="describe":
        if cmd["error"] not in ERRORS:
            raise ValueError("误差类型无效")
        analysis=book.create("analysis",cmd["name"],table,cmd["error"])
        target=book.create("graph",cmd["name"].strip()+" · Graph",analysis)
        book.change(target,style=cmd["style"],points=cmd["points"])
        desc=f"基于 {book.items[table]['name']} 新建 {cmd['name']} 和关联图形 · {cmd['error']}"
    else:
        method=cmd["method"]
        if not isinstance(method,str) or method not in context(doc)["methods"]:
            raise ValueError("方法不适用于当前表格")
        desc="打开 Analyze 并预选 "+METHODS[method][0]+"。实验设计和运行由你确认。"
    plot=None
    new=book.items[target]
    if new["kind"]=="graph" and "plan" not in book.items[new["source"]]:
        source=new["source"]
        result=book.result(source)
        if result[1] and op in ("describe","style"):
            raise ValueError(result[1])
        plot=(result,book.items[source]["error"],new["points"],new["style"])
    return dict(op=op,desc=desc,plot=plot,book=book,target=target,original=uid,
                stamp=stamp(doc),method=cmd.get("method"))
