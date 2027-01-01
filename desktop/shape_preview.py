"""One warm preview worker per open gallery. Only the latest mapping can be committed."""
import json
import sys
from pathlib import Path

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from graph_worker import render
    for line in sys.stdin:
        task = json.loads(line)
        root = Path(task["folder"])
        try:
            render(root,task["style"],preview=lambda:False)
            result = dict(hints=json.loads((root/"proof.json").read_text("utf8")))
        except Exception as exc:
            result = dict(error=str(exc)[:250])
        print(json.dumps(result),flush=True)
    sys.exit()

from shutil import copyfile
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt,QProcess,QTimer,QEvent,QObject,QSize
from PySide6.QtGui import QPixmap,QIcon
from PySide6.QtWidgets import QListWidget,QAbstractItemView,QMessageBox
from analyze import python_path
from shape_cache import Cache,fingerprint


class Previews(QObject):
    def __init__(self,dialog):
        super().__init__(dialog)
        self.ui = dialog
        self.epoch = 0
        self.queue = {}
        self.cache = {}
        if not hasattr(dialog.panel,"shape_thumbs"):
            dialog.panel.shape_thumbs = Cache()
        self.thumbs = dialog.panel.shape_thumbs
        self.hits = 0
        self.context = None
        self.busy = None
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.receive)
        self.proc.errorOccurred.connect(self.failed)
        self.timeout = QTimer(self,singleShot=True,interval=120000)
        self.timeout.timeout.connect(self.proc.kill)
        self.delay = QTimer(self,singleShot=True,interval=150)
        self.delay.timeout.connect(self.start)
        dialog.tiles.verticalScrollBar().valueChanged.connect(lambda:self.delay.start(60))
        self.watch = QTimer(self,interval=350)
        self.watch.timeout.connect(self.refresh)
        self.watch.start()
        self.canvas = dialog.panel.doc.plot
        self.previous = self.canvas.acceptDrops()
        self.canvas.setAcceptDrops(True)
        self.canvas.installEventFilter(self)
        dialog.image.setAcceptDrops(True)
        dialog.image.installEventFilter(self)
        dialog.finished.connect(self.stop)
        self.stamp = self.current()
        from shape_drop import Drop
        self.drop = Drop(self)
        dialog.panel.ensure_map(self.canvas)

    def current(self):
        d = self.ui
        doc = d.panel.doc
        if (d.docked and d.host.active is not doc) or doc.current!=d.uid or doc.pages.get(d.uid) is not self.canvas or d.names!=d.panel.layers.names:
            return None
        obj = doc.book.items[d.uid]
        src = obj["source"]
        report = doc.pages[src]
        token = None
        if "plan" in doc.book.items[src]:
            token = (not report.job and (report.snapshot or {}).get("sha256")) or False
        return (doc.book.versions.get(src),token,obj)

    def refresh(self):
        now = self.current()
        if now is None:
            if not self.ui.docked:
                self.ui.reject()
        elif self.stamp!=now:
            self.stamp = now
            self.ui.rebuild(preserve=True)

    def eventFilter(self,target,event):
        if not hasattr(self,"drop") or not self.watch.isActive():
            return False
        if target is self.canvas and event.type()==QEvent.Type.Hide:
            self.drop.clear()
        if self.drop.event(target,event):
            return True
        if target is self.ui.image and event.type() in (QEvent.Type.DragEnter,QEvent.Type.DragMove,QEvent.Type.Drop) and event.source() is self.ui.tiles:
            if (not self.ui.apply.isEnabled() or self.current()!=self.stamp or
                    self.ui.tiles.currentRow()!=self.ui.list.currentIndex()):
                event.ignore()
            else:
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                if event.type()==QEvent.Type.Drop:
                    key = self.ui.key
                    QTimer.singleShot(0,self,lambda:self.confirm(key))
            return True
        return False

    def confirm(self,key):
        d = self.ui
        if key!=d.key or not d.isVisible():
            return
        if key and QMessageBox.question(d,"应用到当前图","应用「"+key[0]+"」？\n"+d.description())==QMessageBox.StandardButton.Yes and key==d.key:
            d.run("apply")

    def pick(self):
        d = self.ui
        for key in (self.drop.key,d.key):
            if key in self.queue:
                return key
        rect = d.tiles.viewport().rect().adjusted(0,-260,0,260)
        for i in range(d.tiles.count()):
            tile = d.tiles.item(i)
            if not tile.isHidden() and d.tiles.visualItemRect(tile).intersects(rect):
                key = tile.data(Qt.ItemDataRole.UserRole)
                if key in self.queue:
                    return key
        return None

    def store(self,key,thumb,fine,hints):
        self.cache[key] = (thumb,fine,hints)
        if len(self.cache)>8:
            oldest = next(k for k in self.cache if k not in (key,self.ui.key,self.drop.key))
            del self.cache[oldest]
        self.ui.ready(key)
        if key==self.drop.key:
            self.drop.show()

    def digest(self,key):
        d = self.ui
        doc = d.panel.doc
        if self.context is None:
            obj = doc.book.items[d.uid]
            src = obj["source"]
            analysis = doc.book.items[src]
            data = self.stamp[1] if "plan" in analysis else doc.book.result(src)
            self.context = fingerprint([obj,analysis,data,d.panel.layers.obj["appearance"],d.panel.fine.data])
        return fingerprint([self.context,key,d.list.itemData(d.list.findText(key[0]))])

    def start(self):
        if not self.watch.isActive() or self.busy or not self.queue or self.current()!=self.stamp:
            return
        d = self.ui
        key = self.pick()
        if key is None:
            return
        fine = self.queue.pop(key)
        if fine is None:
            from shape_library import apply_mapping
            index = d.list.findText(key[0])
            try:
                fine = apply_mapping(d.panel.fine.data,dict(key[1]),d.list.itemData(index))
            except ValueError as exc:
                d.tiles.item(index).setToolTip(str(exc))
                d.keys.discard(key)
                if self.drop.key==key:
                    self.drop.clear()
                d.problem(key,str(exc))
                self.delay.start(1)
                return
        self.digest_key = self.digest(key)
        prior = self.thumbs.get(self.digest_key)
        if prior is not None:
            self.hits += 1
            pix = QPixmap()
            pix.loadFromData(prior[0],"PNG")
            self.store(key,pix,fine,prior[1])
            self.delay.start(1)
            return
        tmp = TemporaryDirectory()
        self.busy = (key,tmp,self.stamp,fine,self.epoch)
        root = Path(tmp.name)
        try:
            doc = d.panel.doc
            obj = doc.book.items[d.uid]
            src = obj["source"]
            analysis = doc.book.items[src]
            if "plan" in analysis:
                if not self.stamp[1]:
                    raise ValueError("等待来源分析完成")
                for name in ("request.json","data.csv","settings.json","analysis.json","comparisons.csv","estimates.csv"):
                    copyfile(Path(doc.pages[src].tmp.name)/name,root/name)
            else:
                groups,issue = doc.book.result(src)
                if issue:
                    raise ValueError(issue)
                payload = dict(groups=groups,error=analysis["error"],points=obj["points"],chart=obj["style"])
                (root/"description.json").write_text(json.dumps(payload,allow_nan=False),"utf8")
            style = dict(d.panel.layers.obj["appearance"],fine=fine)
            if self.proc.state()==QProcess.ProcessState.NotRunning:
                self.proc.start(str(python_path()),["-I","-X","utf8","-u",str(Path(__file__).resolve())])
            self.timeout.start()
            self.proc.write((json.dumps(dict(folder=tmp.name,style=style))+"\n").encode())
        except (OSError,ValueError) as exc:
            self.complete({"error":str(exc)})

    def receive(self):
        while self.proc.canReadLine():
            try:
                result = json.loads(bytes(self.proc.readLine()))
            except ValueError:
                continue
            if isinstance(result,dict) and ("error" in result or "hints" in result):
                self.complete(result)

    def failed(self,*_):
        self.complete({"error":"预览进程不可用，请检查绘图环境"})

    def complete(self,result):
        if not self.busy:
            return
        key,tmp,stamp,fine,epoch = self.busy
        self.timeout.stop()
        self.busy = None
        if epoch==self.epoch and self.current()==stamp and key in self.ui.keys:
            pix = QPixmap(str(Path(tmp.name)/"preview.png"))
            if "error" in result or pix.isNull():
                self.ui.problem(key,result.get("error","预览未生成"))
                if key==self.drop.key:
                    self.drop.clear()
            else:
                thumb = pix.scaled(1250,900,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
                hints = result.get("hints",[])
                from PySide6.QtCore import QBuffer,QIODevice
                buffer = QBuffer()
                if buffer.open(QIODevice.OpenModeFlag.WriteOnly) and thumb.save(buffer,"PNG",75):
                    data = buffer.data()
                    self.thumbs.put(self.digest_key,(data,hints),data.size())
                buffer.close()
                self.store(key,thumb,fine,hints)
        tmp.cleanup()
        self.delay.start(1)

    def stop(self,*_):
        if not self.watch.isActive():
            return
        from shiboken6 import isValid
        if isValid(self.canvas):
            self.canvas.removeEventFilter(self)
            self.canvas.setAcceptDrops(self.previous)
            self.canvas.destroyed.disconnect(self.ui.reject)
        if isValid(self.drop.ghost):
            self.drop.clear()
            self.drop.ghost.deleteLater()
        self.watch.stop()
        self.delay.stop()
        self.timeout.stop()
        task,self.busy = self.busy,None
        self.proc.kill()
        self.proc.waitForFinished(3000)
        if task:
            task[1].cleanup()


class Tiles(QListWidget):
    def __init__(self):
        super().__init__()
        self.setIconSize(QSize(116,76))
        self.setMinimumWidth(220)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
