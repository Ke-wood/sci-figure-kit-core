"""Visual comparison from frozen reports, outside the live document."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QLabel,QPushButton,
                               QPlainTextEdit,QMessageBox)
from analyze import python_path
from layout_job import inputs
from layout_output import compose
from linked import Book


def pair(doc,plan,key,root):
    for side in ("before","after"):
        book = Book(doc.book.export(""))
        book.items.update(plan[side])
        obj = book.items[key]
        folder = root/side
        folder.mkdir()
        graph = obj["kind"]=="graph"
        page = dict(panels=[dict(graph=key)]) if graph else dict(obj,dpi=150)
        inputs(SimpleNamespace(book=book,pages=doc.pages),page,folder)
        if graph:
            (folder/"layout.json").unlink()


def image(folder):
    if (folder/"layout.json").exists():
        item = json.loads((folder/"layout.json").read_text("utf8"))
        path = compose(folder,item,"png")
    else:
        path = folder/"0"/"preview.png"
    pix = QPixmap(str(path))
    if pix.isNull():
        raise ValueError("预览未生成")
    return pix


class Compare(QDialog):
    def __init__(self,parent,doc,plan,readonly=False):
        super().__init__(parent)
        self.doc,self.plan = doc,plan
        self.proc = self.tmp = None
        self.resize(1024,670)
        self.setWindowTitle("AI 修改对照 · 原结果保留")
        main = QVBoxLayout(self)
        self.menu = QComboBox()
        for entry in plan["diff"]:
            self.menu.addItem(entry["kind"]+" · "+entry["name"],entry["id"])
        main.addWidget(self.menu)
        row = QHBoxLayout()
        main.addLayout(row,1)
        self.images = []
        for label in ("修改前","修改后"):
            col = QVBoxLayout()
            row.addLayout(col,1)
            col.addWidget(QLabel(label))
            view = QLabel()
            view.setAlignment(Qt.AlignmentFlag.AlignCenter)
            view.setMinimumSize(300,260)
            col.addWidget(view,1)
            self.images.append(view)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(135)
        main.addWidget(self.details)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        main.addWidget(self.status)
        row = QHBoxLayout()
        main.addLayout(row)
        back = QPushButton("关闭" if readonly else "取消")
        back.clicked.connect(self.reject)
        row.addWidget(back)
        self.ok = QPushButton(f"应用全部 · {plan['count']} 步 / {len(plan['diff'])} 个对象")
        self.ok.clicked.connect(self.accept)
        self.ok.setVisible(not readonly)
        row.addWidget(self.ok)
        self.menu.currentIndexChanged.connect(self.load)
        self.finished.connect(self.stop)
        self.load()

    def stop(self,*args):
        proc,self.proc = self.proc,None
        if proc:
            if proc.state()!=QProcess.ProcessState.NotRunning:
                proc.kill()
                proc.waitForFinished(3000)
            proc.deleteLater()
        if self.tmp:
            self.tmp.cleanup()
            self.tmp = None

    def load(self,*args):
        self.stop()
        entry = self.plan["diff"][self.menu.currentIndex()]
        self.details.setPlainText("\n".join(f"{v['field']}    {v['before']}  →  {v['after']}" for v in entry["changes"]))
        self.ok.setEnabled(False)
        for view in self.images:
            view.setText("生成预览中…")
        self.status.setText("正在读取原有结果。切换上方列表可查看其他对象。")
        self.tmp = TemporaryDirectory()
        try:
            pair(self.doc,self.plan,entry["id"],Path(self.tmp.name))
            p = self.proc = QProcess(self)
            p.setWorkingDirectory(self.tmp.name)
            p.finished.connect(lambda code,status:self.ready(p,code))
            p.errorOccurred.connect(lambda error:self.ready(p,-1) if error==QProcess.ProcessError.FailedToStart else None)
            timer = QTimer(p)
            timer.setSingleShot(True)
            timer.timeout.connect(p.kill)
            timer.start(120000)
            p.start(str(python_path()),["-I","-X","utf8",str(Path(__file__).with_name("batch_render.py").resolve())])
        except (ValueError,OSError,KeyError) as exc:
            self.status.setText(str(exc))

    def ready(self,p,code):
        if self.proc is not p:
            return
        try:
            if code:
                raise ValueError(bytes(p.readAllStandardError()).decode("utf8","replace")[-300:] or "生成预览失败")
            for name,view in zip(("before","after"),self.images):
                pix = image(Path(self.tmp.name)/name)
                view.setPixmap(pix.scaled(view.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            self.ok.setEnabled(True)
            self.status.setText("当前对象对照已生成。确认将应用列表中的所有修改。")
        except (ValueError,OSError) as exc:
            self.status.setText(str(exc))
        finally:
            self.stop()


def history(chat):
    journal = chat.journal
    dlg = QDialog(chat)
    dlg.resize(650,430)
    dlg.setWindowTitle("AI 操作记录 · 本次项目会话")
    box = QVBoxLayout(dlg)
    text = QPlainTextEdit()
    text.setReadOnly(True)
    box.addWidget(text)
    buttons = QHBoxLayout()
    box.addLayout(buttons)
    def refresh():
        items = chat.doc.book.items
        lines = []
        for e in journal.events:
            names = "、".join(items.get(k,{}).get("name","已移除") for k in e["targets"])
            lines.append(f"{e['time']}  {e['source']}  {e['op']}  ·  {e['count']} 步  ·  {names}")
        text.setPlainText("\n".join(lines) or "尚无操作")
        undo.setEnabled(bool(journal.done))
        redo.setEnabled(bool(journal.future))
        compare.setEnabled(bool(journal.done))
    def handle(op):
        try:
            d = chat.doc
            if d.live:
                d.live.check()
            if d.running() or d.ai_busy or (d.live and d.live.conflict) or chat.journal is not journal:
                raise ValueError("请检查当前任务与项目状态")
            if op=="compare":
                Compare(dlg,d,journal.check(d),True).exec()
            else:
                journal.travel(d,"工作台",op=="redo")
                chat.bridge.bump()
            refresh()
        except ValueError as exc:
            QMessageBox.warning(dlg,"操作记录",str(exc))
    def button(title,op):
        b = QPushButton(title)
        b.clicked.connect(lambda:handle(op))
        buttons.addWidget(b)
        return b
    compare = button("最近批次对照","compare")
    undo = button("撤销整批","undo")
    redo = button("重做整批","redo")
    refresh()
    dlg.exec()
    dlg.deleteLater()
