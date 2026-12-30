"""Confirmed analysis -> independent graphs -> linked layout on the active source."""
from types import SimpleNamespace
from uuid import uuid4
import json

from batch_edit import fingerprint
from collaboration import candidate
from extensions import analyze_plan, discover, require
from linked import Book, summarize
from methods import METHODS, prepare_input
from sheet_formats import descriptive, layout

RULES = """
用户明确要求连续分析或多图时，可建议一个 workflow，必须人工确认。仅从当前表新分析或复用当前分析/图的来源结果。
示例 {"op":"workflow","analysis":{"name":"Comparison","extension":{"id":"sci-figure/anova"},"unit":"animal"},"graphs":[{"name":"Distribution","view":"dot"},{"name":"Means","view":"bar"}],"layout":{"name":"Figure 1","columns":2}}。
analysis 只对表提供，id 必须来自 workflow_methods。先核实独立实验单位和设计，不清楚则询问，不照搬示例。
复用结果时省略 analysis。graphs 最多 8 张，每张用 name 加可选 graph 参数。只分析用空数组。layout 可省略。名称须唯一。不要提供路径。
从当前表同型的新文件导入时加 "import_name":"新表名"，人工选文件。只在明确要求导出整页时加 "export":true。
"""


def available(table):
    return {k:METHODS[e["method"]][0] for k,e in discover()["entries"].items()
            if e["kind"]=="analysis" and layout(table) in METHODS[e["method"]][1]}


def build(doc,cmd,report=None,imported=None):
    from layout_model import grid_panels
    require(isinstance(cmd,dict) and cmd.get("op")=="workflow"
            and set(cmd)<={"op","analysis","graphs","layout","import_name","export"},"连续任务字段无效")
    require(type(cmd.get("export",False)) is bool and (not cmd.get("export") or "layout" in cmd),
            "整页导出需要 Layout")
    graphs = cmd.get("graphs")
    require(isinstance(graphs,list) and len(graphs)<=8,"最多 8 张候选图")
    book = Book(doc.book.export(""))
    current = book.items[doc.current]
    request = None
    created = []
    pages = dict(doc.pages)
    deferred = "import_name" in cmd and imported is None
    if "import_name" in cmd:
        require(current["kind"]=="table" and isinstance(cmd["import_name"],str),"请选择相同表型并指定新表名")
        current = imported if imported is not None else dict(current,id=str(uuid4()),name=cmd["import_name"])
        created.append(book.put(current))
    if current["kind"]=="table":
        spec = cmd.get("analysis")
        require(isinstance(spec,dict) and set(spec)=={"name","extension","unit"},"请指定分析、名称和实验单位")
        plan,trace = analyze_plan(discover()["entries"],spec["extension"],spec["unit"])
        require(layout(current) in METHODS[plan["method"]][1],"分析与来源表型不兼容")
        item = dict(kind="analysis",source=current["id"],id=str(uuid4()),name=spec["name"],
                    extensions=[trace],error=plan["interval"])
        if plan["method"]=="describe":
            if not deferred:
                summarize(descriptive(current),plan["interval"])
        else:
            item["plan"] = plan
            if not deferred:
                request = prepare_input(current,plan,items=book.items)
        source = book.put(item)
        created.append(source)
        if report is not None:
            pages[source] = report
    else:
        require(current["kind"] in ("analysis","graph") and "analysis" not in cmd and graphs,
                "请选择分析或图形复用结果，并指定候选图")
        source = current["source"] if current["kind"]=="graph" else doc.current
        item = book.items[source]
        if "plan" in item:
            require(bool(pages[source].snapshot),"请先更新来源结果")
        else:
            summarize(descriptive(book.items[item["source"]]),item["error"])
    ids = []
    for spec in graphs:
        require(isinstance(spec,dict) and isinstance(spec.get("name"),str)
                and set(spec)<={"name","view","style","points","extensions"},"候选图参数无效")
        uid = book.create("graph",spec["name"],source)
        patch = {k:v for k,v in spec.items() if k!="name"}
        if patch and not deferred and (request is None or report is not None):
            proxy = SimpleNamespace(current=uid,pages=pages,book=book)
            book.put(candidate(proxy,dict(op="graph",**patch)))
        created.append(uid)
        ids.append(uid)
    if "layout" in cmd:
        spec = cmd["layout"]
        require(ids and isinstance(spec,dict) and set(spec)=={"name","columns"}
                and isinstance(spec["name"],str) and type(spec["columns"]) is int
                and 1<=spec["columns"]<=len(ids),"请指定有效版面名称与列数")
        uid = book.create("layout",spec["name"])
        panels = [dict(graph=k,x=0,y=0,w=30,h=25) for k in ids]
        book.change(uid,panels=grid_panels(dict(book.items[uid],panels=panels),spec["columns"]))
        created.append(uid)
    details = dict(source=book.items[item["source"]]["name"],analysis=item["name"],reuse="analysis" not in cmd,
                   settings=item.get("plan",dict(interval=item["error"])),graphs=graphs,layout=cmd.get("layout"))
    details.update(import_pending=deferred,export=cmd.get("export",False))
    if current["kind"]=="table":
        details["unit"] = cmd["analysis"]["unit"]
        details["format"] = layout(current)
        if not deferred:
            details["rows"] = sum(any(v.strip() for v in row) for row in current["rows"])
    return SimpleNamespace(request=request,objects=[book.items[k] for k in created],details=details,
                           source=item["source"],trace=item.get("extensions"))


def outline(info):
    plan = info["settings"]
    method = plan.get("method","describe")
    unit = info.get("unit",plan.get("unit","请核对原始设计"))
    lines = ["来源表    "+info["source"]]
    if "rows" in info:
        lines.append(f'{info["format"]}   ·   {info["rows"]} 个非空行，行数不一定等于独立样本量')
    lines.extend(["",("复用结果    " if info["reuse"] else "新建分析    ")+info["analysis"],
                  METHODS[method][0],f'实验单位    {unit}    ·    区间 / 误差    {plan["interval"]}'])
    if info["graphs"]:
        lines.extend(["","关联图形"])
        for i,graph in enumerate(info["graphs"],1):
            lines.append(f'{i}.  {graph["name"]}    ·    {graph.get("view","默认图型")}')
    page = info["layout"]
    if page:
        lines.extend(["",f'Layout    {page["name"]}    ·    {page["columns"]} 列'])
    if info["export"]:
        lines.append("查看投稿检查后，自行选择保存位置或返回工作台。")
    lines.extend(["","请核对实验单位、设计和误差。新分析完成后再校验可用图型。",
                  "仅新增对象。确认后可停止正在进行的分析，完成后保留可编辑项目。"])
    return "\n".join(lines)


def preview(doc,cmd,imported=None):
    from actions import stamp
    try:
        task = build(doc,cmd,imported=imported)
        details = json.dumps(task.details,ensure_ascii=False,indent=2)
        require(len(details)<=6000,"建议过长，请分步操作")
    except (KeyError,TypeError,IndexError,AttributeError,OverflowError,RecursionError) as exc:
        raise ValueError("连续任务参数无效") from exc
    return dict(op="workflow",stamp=stamp(doc),base=fingerprint(doc),command=cmd,details=task.details,
                imported=imported,trace=task.trace,
                plot=None,desc=outline(task.details),parameters=details)


def calculate(parent,request,source):
    from analyze import Report
    from PySide6.QtWidgets import QDialog,QLabel,QVBoxLayout,QPushButton
    dlg = QDialog(parent)
    dlg.setWindowTitle("连续任务")
    box = QVBoxLayout(dlg)
    from PySide6.QtWidgets import QProgressBar
    method = request.get("plan",{}).get("method","")
    title = METHODS[method][0] if method in METHODS else "统计分析"
    box.addWidget(QLabel("正在运行 "+title+" · 尚未写入项目"))
    progress = QProgressBar()
    progress.setRange(0,0)
    box.addWidget(progress)
    stop = QPushButton("停止并放弃本次任务")
    box.addWidget(stop)
    stop.clicked.connect(dlg.reject)
    report = Report()
    def finished():
        if report.job is None:
            dlg.accept()
    try:
        report.refreshed.connect(finished)
        report.start(request,source)
        if report.job is not None and not dlg.exec():
            raise ValueError("任务已停止，未添加对象")
        require(bool(report.snapshot),report.message.text())
        return report
    except Exception:
        if report.job is not None:
            proc = report.job
            proc.kill()
            proc.waitForFinished(3000)
        report.deleteLater()
        raise
    finally:
        report.refreshed.disconnect(finished)
        dlg.deleteLater()


def run(chat,proposal):
    d = chat.doc
    def unchanged():
        require(chat.safe(proposal["stamp"]) and fingerprint(d)==proposal["base"],"来源或结果已变化，请重新预览")
    unchanged()
    imported = proposal["imported"]
    require(not proposal["details"]["import_pending"],"请先选择来源文件")
    task = build(d,proposal["command"],imported=imported)
    require(task.details==proposal["details"] and task.trace==proposal["trace"],"分析定义已变化，请重新预览")
    report = None
    added = []
    old = d.current
    try:
        if task.request is not None:
            report = calculate(chat,task.request,task.source)
            unchanged()
            checked = build(d,proposal["command"],report,imported)
            require(task.request==checked.request and task.details==checked.details
                    and task.trace==checked.trace,"分析定义发生变化")
            task = checked
        if proposal.get("gallery") and proposal["command"]["graphs"]:
            from flow_gallery import choose
            task.objects = choose(chat,task,report,proposal["command"])
            unchanged()
        for item in task.objects:
            uid = d.book.put(item)
            added.append(uid)
            if report is not None and item["kind"]=="analysis":
                report.token = d.book.versions.get(uid,0)
                d.make_page(uid,report)
            else:
                d.make_page(uid)
        d.redraw(added)
        d.tabs.setCurrentWidget(d.pages[added[-1]])
        d.refresh()
        d.structure.emit()
        d.mark()
    except Exception:
        d.tabs.setCurrentWidget(d.pages[old])
        for uid in reversed(added):
            page = d.pages.pop(uid,None)
            if page is not None:
                d.tabs.removeTab(d.tabs.indexOf(page))
                page.deleteLater()
            d.book.items.pop(uid,None)
            d.book.cache.pop(uid,None)
            d.book.versions.pop(uid,None)
        if report is not None and not report.parent():
            report.deleteLater()
        d.refresh()
        raise
    from flow_tools import remember
    remember(chat,old,added,proposal["command"])
    if "discussion" in proposal:
        chat.flows[-1]["discussion"]=proposal["discussion"]
    chat.journal.log(proposal.get("origin","侧栏"),"workflow",added,len(added))
    chat.bridge.bump()
    return added


def select_file(chat,proposal):
    from pathlib import Path
    from PySide6.QtWidgets import QFileDialog,QInputDialog
    from external_reader import read_stable,sheets
    path,_ = QFileDialog.getOpenFileName(chat,"导入为独立数据表 · 首行列名","","Data (*.csv *.tsv *.xlsx)")
    if not path:
        return None
    suffix = Path(path).suffix.lower()
    sheet = ""
    if suffix==".xlsx":
        sheet,ok = QInputDialog.getItem(chat,"Excel","工作表",sheets(path),0,False)
        if not ok:
            return None
    require(chat.safe(proposal["stamp"]),"来源对象已变化")
    kind = proposal["details"]["format"]
    (headers,rows),_ = read_stable(dict(path=path,kind=kind,sheet=sheet,encoding="utf-8-sig",
                                        delimiter="\t" if suffix==".tsv" else ",",first_header=True,current_headers=None))
    table = dict(id=str(uuid4()),kind="table",layout=kind,name=proposal["command"]["import_name"],
                 headers=headers,rows=rows)
    local = preview(chat.doc,proposal["command"],table)
    local["desc"] = (f"新表 · {Path(path).name} {sheet} · {len(rows)} 行 × {len(headers)} 列\n"
                     +json.dumps([headers,*rows[:5]],ensure_ascii=False)[:1500]+"\n"+local["desc"])
    if "origin" in proposal:
        local["origin"] = proposal["origin"]
    if "discussion" in proposal:
        local["discussion"] = proposal["discussion"]
    return local


def offer_export(chat,uid):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QPushButton
    from actions import stamp
    d = chat.doc
    token = stamp(d)
    job = d.pages[uid].job
    dialog = QDialog(chat)
    dialog.setWindowTitle("投稿前检查 · 已保留可编辑版面")
    dialog.resize(560,350)
    box = QVBoxLayout(dialog)
    text = QPlainTextEdit(readOnly=True)
    text.setPlainText("正在检查整页与分图…")
    box.addWidget(text)
    choose = QPushButton("选择导出位置 · SVG / PDF / PNG")
    choose.setEnabled(False)
    choose.clicked.connect(dialog.accept)
    box.addWidget(choose)
    close = QPushButton("返回工作台")
    close.clicked.connect(dialog.reject)
    box.addWidget(close)
    timer = QTimer(dialog)
    def poll():
        if stamp(d)!=token:
            timer.stop()
            choose.setEnabled(False)
            text.setPlainText("项目已变化，请重新检查。")
        elif not job.proc:
            timer.stop()
            if not job.images or len(job.images)!=len(d.book.items[uid]["panels"]):
                text.setPlainText(job.message or "整页预览失败，请检查图形。")
                return
            text.setPlainText("\n\n".join(job.checks()+["请人工核对误差、独立重复、标注和期刊要求。"]))
            choose.setEnabled(True)
    timer.timeout.connect(poll)
    if not job.proc and not job.images:
        job.start()
    timer.start(200)
    accepted = dialog.exec()
    timer.stop()
    dialog.deleteLater()
    if accepted and choose.isEnabled() and chat.safe(token):
        job.choose()
        chat.status.setText("正在导出整页，请查看 Layout 状态" if job.exporting else
                            "未启动导出，已保留可编辑版面。可在 Layout 重新选择导出位置。")
    elif not accepted:
        chat.status.setText("已保留可编辑版面，未导出文件。可在 Layout 继续检查和导出。")
