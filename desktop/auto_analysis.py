"""Opt-in per-analysis debounce. Scope is the current in-memory project."""
from copy import deepcopy
from time import monotonic
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QAbstractItemView
from methods import binding,prepare_input
from sheet_formats import headers,layout


def eligible(item,items):
    plan = item.get("plan")
    if not plan or binding(plan) or plan.get("design"):
        return False
    return layout(items[item["source"]]) in ("Column","Long","XY","Grouped")


def signature(item,items):
    table = items[item["source"]]
    kind = layout(table)
    labels = tuple(r[0] for r in table["rows"]) if kind in ("Long","Grouped") else ()
    return (item["source"],deepcopy(item["plan"]),kind,tuple(headers(table)),labels)


class Automatic:
    def __init__(self,doc):
        self.doc = doc
        self.timer = QTimer(doc)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.run)
        self.reset()

    def reset(self):
        self.timer.stop()
        self.rules = {}
        self.queue = {}
        self.notes = {}

    def configure(self,key,seconds):
        items = self.doc.book.items
        self.queue.pop(key,None)
        self.rules.pop(key,None)
        self.notes.pop(key,None)
        if seconds and eligible(items[key],items):
            self.rules[key] = (seconds,signature(items[key],items))

    def valid(self,key):
        items = self.doc.book.items
        if key not in self.rules:
            return False
        if key not in items or not eligible(items[key],items) or signature(items[key],items)!=self.rules[key][1]:
            self.configure(key,0)
            self.notes[key] = "结构或参数变化，已切回手动"
            return False
        return True

    def changed(self,source):
        for key in list(self.rules):
            if self.valid(key) and self.doc.book.items[key]["source"]==source:
                self.queue[key] = (monotonic()+self.rules[key][0],self.doc.book.versions.get(key,0))
                self.notes[key] = "等待自动重算"
        if self.queue:
            self.timer.start(200)

    def run(self):
        doc = self.doc
        if not self.queue:
            return
        if (doc.running() or doc.ai_busy or QApplication.activeModalWidget() or
                (doc.live and doc.live.conflict)):
            self.timer.start(500)
            return
        for key,(due,version) in list(self.queue.items()):
            if not self.valid(key) or due>monotonic():
                continue
            item = doc.book.items[key]
            source = item["source"]
            view = doc.pages[source].surface()
            if QAbstractItemView.state(view)==QAbstractItemView.State.EditingState:
                continue
            self.queue.pop(key)
            self.notes.pop(key,None)
            report = doc.pages[key]
            if report.snapshot or version!=report.token:
                continue
            try:
                req = prepare_input(doc.book.items[source],item["plan"],items=doc.book.items)
                report.start(req,source)
            except (ValueError,KeyError,OSError) as exc:
                report.clear("自动重算未完成 · "+str(exc))
                self.notes[key] = "请检查数据和参数"
                doc.refresh()
            break
        if self.queue:
            self.timer.start(250)
