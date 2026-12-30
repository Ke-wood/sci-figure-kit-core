"""Review rendered candidates before adding any pages to the active document."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QGridLayout,QCheckBox,QLabel,
                               QProgressBar,QPushButton,QScrollArea,QWidget)
from analyze import python_path
from layout_job import inputs
from linked import Book,validate_links
from layout_model import grid_panels
from extensions import require


def subset(objects,indices,columns):
    graphs = [o for o in objects if o["kind"]=="graph"]
    chosen = {graphs[i]["id"] for i in indices}
    require(chosen,"请至少保留一张图")
    result = []
    for obj in objects:
        if obj["kind"]=="graph" and obj["id"] not in chosen:
            continue
        if obj["kind"]=="layout":
            panels = [p for p in obj["panels"] if p["graph"] in chosen]
            obj = dict(obj,panels=grid_panels(dict(obj,panels=panels),min(columns,len(panels))))
        result.append(obj)
    return result


class Gallery(QDialog):
    def __init__(self,parent,graphs,folder):
        super().__init__(parent)
        self.setWindowTitle("连续任务 · 选择要保留的图形")
        self.resize(1020,720)
        self.folder = folder
        self.graphs = graphs
        box = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0,len(graphs))
        box.addWidget(self.bar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        cards = QWidget()
        grid = QGridLayout(cards)
        scroll.setWidget(cards)
        box.addWidget(scroll,1)
        self.cards = []
        self.done_indices = set()
        for i,graph in enumerate(graphs):
            cell = QVBoxLayout()
            check = QCheckBox(graph["name"].replace("&","&&"))
            check.setEnabled(False)
            check.toggled.connect(self.update_count)
            header = QHBoxLayout()
            header.addWidget(check,1)
            zoom = QPushButton("放大查看")
            zoom.setEnabled(False)
            zoom.clicked.connect(lambda _,index=i:self.zoom(index))
            check.toggled.connect(lambda _,c=check,z=zoom:z.setEnabled(c.isEnabled()))
            header.addWidget(zoom)
            cell.addLayout(header)
            image = QLabel("等待渲染")
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            image.setMinimumSize(360,180)
            cell.addWidget(image)
            note = QLabel()
            note.setTextFormat(Qt.TextFormat.PlainText)
            note.setWordWrap(True)
            cell.addWidget(note)
            self.cards.append((check,image,note))
            grid.addLayout(cell,i//2,i%2)
        row = QHBoxLayout()
        box.addLayout(row)
        cancel = QPushButton("取消整个任务")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.keep = QPushButton()
        self.keep.clicked.connect(self.accept)
        row.addWidget(self.keep)
        self.update_count()
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(str(folder))
        self.proc.readyReadStandardOutput.connect(self.read)
        self.proc.finished.connect(self.complete)
        self.proc.errorOccurred.connect(self.failed)
        self.timer = QTimer(self,singleShot=True)
        self.timer.timeout.connect(self.proc.kill)
        self.timer.start(240000)
        self.progress()
        self.proc.start(str(python_path()),["-I","-X","utf8",str(Path(__file__).with_name("flow_render.py").resolve())])

    def zoom(self,index):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.graphs[index]["name"])
        box = QVBoxLayout(dialog)
        scroll = QScrollArea()
        label = QLabel()
        pix = QPixmap(str(self.folder/str(index)/"preview.png"))
        label.setPixmap(pix)
        label.resize(pix.size())
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll.setWidget(label)
        box.addWidget(scroll)
        dialog.resize(1100,680)
        dialog.exec()
        dialog.deleteLater()

    def progress(self):
        n = len(self.done_indices)
        self.bar.setValue(n)
        if n<len(self.cards):
            self.status.setText(f"绘制并检查 {n+1}/{len(self.cards)} · "+self.graphs[n]["name"])
        else:
            self.status.setText("勾选要保留的图形，排版将自动重排。可在工作台继续编辑。")

    def selection(self):
        return [i for i,(check,_,_) in enumerate(self.cards) if check.isChecked()]

    def update_count(self):
        n = len(self.selection())
        self.keep.setText(f"保留 {n} 张并继续")
        self.keep.setEnabled(n>0 and len(self.done_indices)==len(self.cards))

    def read(self):
        while self.proc.canReadLine():
            try:
                data = json.loads(bytes(self.proc.readLine()))
                i = data["index"]
                if i!=len(self.done_indices) or i>=len(self.cards):
                    continue
                check,image,note = self.cards[i]
                pix = QPixmap(str(self.folder/str(i)/"preview.png"))
                if "error" in data or pix.isNull():
                    image.setText("此图未生成")
                    note.setText(data.get("error","预览不可用"))
                else:
                    image.setPixmap(pix.scaled(445,330,Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
                    note.setText("\n".join(data["hints"]) or "请核对误差定义、遮挡和分组配色")
                    check.setEnabled(True)
                    check.setChecked(True)
                self.done_indices.add(i)
                self.progress()
                self.update_count()
            except (ValueError,KeyError,TypeError,IndexError):
                continue

    def failed(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.status.setText("无法启动绘图进程，请取消并检查环境")

    def complete(self,*args):
        self.timer.stop()
        self.read()
        if len(self.done_indices)!=len(self.cards):
            self.status.setText("绘图中断，请取消并检查环境或减少图形数量")
        elif not any(c.isEnabled() for c,_,_ in self.cards):
            self.status.setText("没有可用图形，请取消并调整参数")

    def stop(self):
        self.timer.stop()
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(3000)


def choose(chat,task,report,cmd):
    doc = chat.doc
    book = Book(doc.book.export(""))
    pages = dict(doc.pages)
    for obj in task.objects:
        book.put(obj)
        if obj["kind"]=="analysis" and report is not None:
            pages[obj["id"]] = report
    graphs = [o for o in task.objects if o["kind"]=="graph"]
    with TemporaryDirectory() as name:
        folder = Path(name)
        inputs(SimpleNamespace(book=book,pages=pages),dict(panels=[dict(graph=g["id"]) for g in graphs]),folder)
        dlg = Gallery(chat,graphs,folder)
        try:
            require(dlg.exec(),"连续任务已取消，未新增对象")
            indices = dlg.selection()
        finally:
            dlg.stop()
            dlg.deleteLater()
    result = subset(task.objects,indices,cmd.get("layout",{}).get("columns",1))
    validate_links(dict(objects=[*doc.book.items.values(),*result],draft=""))
    return result
