"""Watch one local project's atomic file replacements. Never merge silently."""
from PySide6.QtCore import QObject, QFileSystemWatcher, QTimer
from PySide6.QtWidgets import QApplication, QAbstractItemView
from projects import NAME, load_snapshot


def describe(data):
    return {x["id"]:x for x in data.get("objects",[])}


def compare(local,disk):
    left,right = describe(local),describe(disk)
    lines = []
    for key in dict.fromkeys([*left,*right]):
        a,b = left.get(key),right.get(key)
        if not a or not b:
            lines.append(("仅本地  " if a else "仅磁盘  ")+(a or b)["name"])
        elif a!=b:
            fields = [k for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)]
            if "rows" in fields:
                different = sum(u!=v for u,v in zip(a["rows"],b["rows"]))+abs(len(a["rows"])-len(b["rows"]))
                fields[fields.index("rows")] = f"{different} 行不同"
            lines.append(a["name"]+" · "+", ".join(fields))
    if local.get("draft")!=disk.get("draft"):
        lines.append("AI 草稿有差异")
    return "\n".join(lines) or "对象内容一致，磁盘版本号已变化"


class LiveProject(QObject):
    def __init__(self,host,doc,identity):
        super().__init__(host)
        self.closed = False
        self.host,self.doc,self.identity = host,doc,identity
        self.path = doc.folder/NAME
        self.conflict = ""
        self.stamp = None
        self.watcher = QFileSystemWatcher(self)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.check)
        self.watcher.fileChanged.connect(self.queue)
        self.watcher.directoryChanged.connect(self.queue)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.scan)
        self.poll.start(2000)
        self.queue()

    def queue(self,*args):
        if not self.closed:
            self.delay.start(320)

    def stop(self):
        self.closed = True
        self.delay.stop()
        self.poll.stop()
        paths = self.watcher.files()+self.watcher.directories()
        if paths:
            self.watcher.removePaths(paths)

    def stat(self):
        try:
            s=self.path.stat()
            return s.st_mtime_ns,s.st_size,s.st_ino
        except OSError:
            return None

    def scan(self):
        if self.stat()!=self.stamp and not self.delay.isActive():
            self.queue()

    def flag(self,message):
        self.conflict = message
        d = self.doc
        if message:
            d.timer.stop()
        d.node.setText(0,d.folder.name+(" *" if d.dirty else "")+("  ⚠" if message else ""))
        d.node.setToolTip(0,str(d.folder)+"\n"+message)
        if d is self.host.active:
            self.host.sync_status()

    def read(self):
        obj,rev,_ = load_snapshot(self.path)
        if obj["id"]!=self.identity:
            raise ValueError("目录已换成另一个项目，请将本地项目另存")
        return obj["data"],rev

    def check(self,force=False):
        if self.closed:
            return
        d = self.doc
        self.delay.stop()
        if QApplication.activeModalWidget() and not force:
            self.queue()
            return
        for path,watched in [(d.folder,self.watcher.directories()),(self.path,self.watcher.files())]:
            if path.exists() and str(path) not in watched:
                self.watcher.addPath(str(path))
        self.stamp = self.stat()
        try:
            data,rev = self.read()
        except (OSError,ValueError) as exc:
            self.flag("磁盘项目不可用，已保留编辑区 · "+str(exc))
            return
        if rev==d.revision and not force:
            if self.conflict:
                self.flag("")
                if d.auto and d.dirty:
                    d.timer.start(3000)
            return
        editor = QAbstractItemView.state(d.table.surface())
        if d.running() or getattr(d,"ai_busy",False):
            self.flag("磁盘有新版本 · 当前任务结束后再处理")
            self.queue()
            return
        if not force and (d.dirty or editor==QAbstractItemView.State.EditingState):
            self.flag("磁盘有新版本 · 已暂停自动保存")
            if not d.dirty:
                self.queue()
            return
        uid = d.current
        row,col = d.table.currentRow(),d.table.currentColumn()
        d.timer.stop()
        d.populate(data)
        d.revision = rev
        if uid in d.pages:
            d.tabs.setCurrentWidget(d.pages[uid])
            if d.table is d.pages[uid] and 0<=row<d.table.rowCount() and 0<=col<d.table.columnCount():
                d.table.setCurrentCell(row,col)
        self.flag("")
        if d is self.host.active:
            self.host.statusBar().showMessage("已读取磁盘更新    "+str(d.folder),4500)

    def reload(self):
        self.check(True)
