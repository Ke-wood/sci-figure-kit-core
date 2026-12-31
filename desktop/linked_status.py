"""Expose downstream result freshness from the table inspector."""
from PySide6.QtWidgets import QPushButton,QMenu,QMessageBox
from methods import binding,prepare_input
from relations import relatives
from auto_analysis import eligible


def status(doc,key):
    obj = doc.book.items[key]
    if "plan" not in obj:
        return "检查数据" if doc.book.result(key)[1] else "实时"
    page = doc.pages[key]
    if page.job is not None:
        return "计算中" if page.message.text()=="分析中…" else "旧任务结束中"
    return "已计算" if page.snapshot else "待更新"


def recompute(doc,key):
    obj = doc.book.items[key]
    page = doc.pages[key]
    if page.job is not None or page.snapshot or binding(obj["plan"]):
        return
    source = obj["source"]
    token = page.token
    plan = obj["plan"]
    message = f"{obj['name']} · {plan['method']}\n来源 {doc.book.items[source]['name']}\n请确认实验单位、列名、顺序和参照组仍适用。按原参数重新运行？"
    if QMessageBox.question(doc.tabs,"重算关联分析",message,QMessageBox.StandardButton.Yes|
            QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
        return
    if doc.pages.get(key) is not page or page.token!=token or page.job is not None or page.snapshot:
        return
    try:
        request = prepare_input(doc.book.items[source],plan,items=doc.book.items)
        page.start(request,source)
    except (ValueError,KeyError,OSError) as exc:
        QMessageBox.warning(doc.tabs,"请检查数据与分析参数",str(exc))


class LinkedStatus(QPushButton):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.setMenu(QMenu(self))
        self.menu().aboutToShow.connect(self.populate)

    def update_state(self):
        doc = self.doc
        items = doc.book.items
        downstream = relatives(items,doc.current)[1]
        self.keys = [k for k in downstream if items[k]["kind"]=="analysis"]
        graphs = sum(items[k]["kind"]=="graph" for k in downstream)
        self.setVisible(bool(self.keys))
        states = [status(doc,k) for k in self.keys]
        pending = sum(s not in ("实时","已计算") for s in states)
        self.setText(f"联动   {len(states)} 分析 · {graphs} 图   "+(f"待处理 {pending}" if pending else "已同步"))
        auto = doc.automatic
        count = sum(auto.valid(k) for k in self.keys)
        if count:
            self.setText(self.text()+f" · 自动 {count}")
        self.setToolTip("\n".join(f"{items[k]['name']} · {s}" for k,s in zip(self.keys,states)))

    def populate(self):
        menu = self.menu()
        menu.clear()
        doc = self.doc
        for k in self.keys:
            item = doc.book.items[k]
            state = status(doc,k)
            auto = doc.automatic
            if k in auto.notes:
                state += " · "+auto.notes[k]
            name = item["name"].replace("&","&&")
            sub = menu.addMenu(f"{name}   ·   {state}")
            sub.addAction("查看结果",lambda checked=False,key=k:doc.tabs.setCurrentWidget(doc.pages[key]))
            if status(doc,k)=="待更新" and not binding(item["plan"]):
                sub.addAction("按原参数重算…",lambda checked=False,key=k:recompute(doc,key))
            if eligible(item,doc.book.items):
                policy = sub.addMenu("自动重算 · 本次会话")
                for delay in (0,1,3,10):
                    label = f"停止编辑 {delay} 秒后" if delay else "手动"
                    action = policy.addAction(label)
                    action.setCheckable(True)
                    action.setChecked(auto.rules.get(k,(0,))[0]==delay)
                    action.triggered.connect(lambda checked=False,key=k,s=delay:self.set_delay(key,s))
            if "plan" in item and doc.pages[k].job is None:
                sub.addAction("核对参数…",lambda checked=False,key=k:self.review(key))
            for child in doc.book.children(k):
                if doc.book.items[child]["kind"]=="graph":
                    label = doc.book.items[child]["name"].replace("&","&&")
                    sub.addAction("Graph · "+label,lambda checked=False,key=child:doc.tabs.setCurrentWidget(doc.pages[key]))

    def set_delay(self,key,delay):
        if key in self.doc.book.items:
            self.doc.automatic.configure(key,delay)
            self.update_state()

    def review(self,key):
        self.doc.tabs.setCurrentWidget(self.doc.pages[key])
        self.doc.analyze(key)
