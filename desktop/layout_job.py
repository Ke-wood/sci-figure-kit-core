"""Render only current Layout references. Never fall back to an obsolete PNG."""
import json
from pathlib import Path
import shutil
import tempfile
from PySide6.QtCore import QObject,QTimer,QProcess
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFileDialog
from analyze import python_path
from graph_style import resolve
from layout_output import compose


def inputs(doc,item,folder):
    if not item["panels"]:
        raise ValueError("请先加入图形")
    (folder/"layout.json").write_text(json.dumps(item),"utf8")
    for i,p in enumerate(item["panels"]):
        graph = doc.book.items[p["graph"]]
        source = graph["source"]
        analysis = doc.book.items[source]
        plan = analysis.get("plan",{})
        style = resolve(graph,plan)
        part = folder/str(i)
        part.mkdir()
        (part/"appearance.json").write_text(json.dumps(style),"utf8")
        if plan:
            report = doc.pages[source]
            if not report.snapshot or not report.tmp or report.job:
                raise ValueError(graph["name"]+" 的来源已变化或尚未就绪，请重新分析")
            for name in ("request.json","data.csv","settings.json","analysis.json","comparisons.csv","estimates.csv"):
                shutil.copyfile(Path(report.tmp.name)/name,part/name)
        else:
            groups,problem = doc.book.result(source)
            if problem or not groups or len(groups)>12:
                raise ValueError(graph["name"]+" · "+(problem or "请检查分组数量"))
            payload = dict(groups=groups,error=analysis["error"],points=graph["points"],chart=graph["style"])
            (part/"description.json").write_text(json.dumps(payload,allow_nan=False),"utf8")


class LayoutJob(QObject):
    def __init__(self,page):
        super().__init__(page)
        self.page = page
        self.delay = QTimer(self,singleShot=True)
        self.delay.timeout.connect(self.preview)
        self.timer = QTimer(self,singleShot=True)
        self.timer.timeout.connect(self.abort)
        self.proc = None
        self.tmp = None
        self.images = []
        self.partial = {}
        self.legend = None
        self.exporting = False
        self.message = ""
        self.issues = []

    def checks(self):
        from preflight import layout_checks
        hints = self.issues if self.images else ["分图检查尚未就绪，请等待预览或检查图形来源"]
        return hints+layout_checks(self.page.item)

    def proof(self):
        from preflight import show_report
        show_report(self.page,self.checks())

    def summary(self,message="版面预览已更新"):
        self.notify(message+f" · 投稿检查 {len(self.checks())} 项提示")

    def notify(self,message):
        self.message = message
        if self.page.doc.tabs.currentWidget() is self.page:
            self.page.doc.layout_tools.status.setText(message)

    def abort(self):
        self.stop()
        self.notify("整页绘制超时，请减少分图或降低分辨率")

    def stop(self):
        self.exporting = False
        self.delay.stop()
        self.timer.stop()
        proc,self.proc = self.proc,None
        if proc:
            proc.kill()
            proc.waitForFinished(3000)
            proc.deleteLater()
        self.tmp = None

    def invalidate(self):
        interrupted = self.exporting
        self.stop()
        self.images = []
        self.partial.clear()
        self.legend = None
        if interrupted:
            self.notify("页面或数据有变动，本次导出已取消，请重新导出")
            return
        self.notify("")
        if self.page.isVisible():
            self.delay.start(220)

    def preview(self):
        if not self.proc and self.page.isVisible() and self.page.item["panels"] and not self.images:
            self.start()

    def choose(self):
        filename,selected = QFileDialog.getSaveFileName(self.page,"整页出版导出","Figure",
                                                        "PDF (*.pdf);;SVG (*.svg);;PNG (*.png)")
        if filename:
            path = Path(filename)
            if not path.suffix:
                path = path.with_suffix("."+selected[:3].lower())
            self.start(path)

    def start(self,path=None):
        if self.exporting:
            self.notify("正在导出整页，请等待当前任务完成")
            return
        self.stop()
        try:
            ext = path.suffix[1:].lower() if path else ""
            if path and ext not in ("pdf","png","svg"):
                raise ValueError("请选择 PDF、SVG 或 PNG")
            if path and path.exists():
                raise ValueError("文件已存在，请使用新文件名")
            self.tmp = tempfile.TemporaryDirectory()
            root = Path(self.tmp.name)
            inputs(self.page.doc,self.page.item,root)
            self.exporting = bool(path)
            self.notify("正在导出整页…" if path else "正在按版面尺寸绘制…")
            proc = self.proc = QProcess(self)
            proc.setWorkingDirectory(str(root))
            proc.readyReadStandardOutput.connect(lambda:self.progress(proc,root))
            proc.finished.connect(lambda code,*_:self.done(proc,code,path))
            proc.errorOccurred.connect(lambda error:self.done(proc,-1,path)
                                       if error==QProcess.ProcessError.FailedToStart else None)
            self.timer.start(240000)
            proc.start(str(python_path()),["-I","-X","utf8",str(Path(__file__).with_name("layout_render.py").resolve()),ext])
        except (ValueError,OSError) as exc:
            self.stop()
            self.notify(str(exc))

    def progress(self,proc,root):
        if self.proc is not proc or self.exporting:
            return
        while proc.canReadLine():
            parts = bytes(proc.readLine()).split()
            if len(parts)!=2 or parts[0]!=b"panel" or not parts[1].isdigit():
                continue
            index = int(parts[1])
            image = QPixmap(str(root/str(index)/"preview.png"))
            if not image.isNull():
                self.partial[index] = image
                self.page.update()
                self.notify(f"正在更新分图 {index+1} / {len(self.page.item['panels'])}")

    def done(self,proc,code,path):
        if proc is not self.proc:
            return
        self.timer.stop()
        self.exporting = False
        self.proc = None
        proc.deleteLater()
        root = Path(self.tmp.name)
        try:
            if code:
                msg = bytes(proc.readAllStandardError()).decode("utf8","replace").strip().splitlines()
                raise ValueError(msg[-1] if msg else "请检查绘图环境")
            item = self.page.item
            images = [QPixmap(str(root/str(i)/"preview.png")) for i in range(len(item["panels"]))]
            if any(img.isNull() for img in images):
                raise ValueError("分图预览读取失败")
            self.partial.clear()
            self.legend = QPixmap(str(root/"key.png")) if item["uniform"].get("legend") else None
            self.axes = [json.loads((root/str(i)/"axes.json").read_text("utf8")) for i in range(len(images))]
            self.images = images
            self.page.update()
            from preflight import layout_proof
            notes = json.loads((root/"warnings.json").read_text("utf8"))
            notes = layout_proof(notes,item["panels"],self.page.doc.book.items)
            for i,p in enumerate(item["panels"]):
                if any(min(p["x"]+p["w"],q["x"]+q["w"])-max(p["x"],q["x"])>.01 and
                       min(p["y"]+p["h"],q["y"]+q["h"])-max(p["y"],q["y"])>.01
                       for q in item["panels"][:i]):
                    notes.append("分图有重叠，请检查或重新排列")
                    break
            message = "版面预览已更新"
            if path:
                final = compose(root,item,path.suffix[1:].lower())
                with final.open("rb") as src,path.open("xb") as dest:
                    shutil.copyfileobj(src,dest)
                message = "已导出 "+path.name
            self.issues = notes
            self.summary(message)
        except Exception as exc:
            self.notify("整页绘制失败 · "+str(exc))
        finally:
            self.tmp = None
