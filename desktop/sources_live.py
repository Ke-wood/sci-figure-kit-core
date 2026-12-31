"""Machine-local bindings. Project content alone can never initiate a file read."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
from PySide6.QtCore import QObject,QTimer,QSettings,QFileSystemWatcher,Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (
    QApplication,QDialog,QFileDialog,QCheckBox,QComboBox,QFormLayout,QHBoxLayout,
    QLabel,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout,QMessageBox,QAbstractItemView,
)
from external_reader import changes,digest,stamp,read_stable,sheets
from messages import project_key

POOL=ThreadPoolExecutor(max_workers=2)


class Sources(QObject):
    def __init__(self,host,doc,identity):
        super().__init__(host)
        self.host,self.doc=host,doc
        self.settings=QSettings(str(host.prefs.path.parent/"table-links.ini"),QSettings.Format.IniFormat)
        self.settings.beginGroup(project_key(doc.folder,identity))
        self.links={}
        self.seen={}
        self.pending={}
        self.jobs={}
        self.watcher=QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self.changed)
        self.watcher.directoryChanged.connect(self.changed)
        self.tick=QTimer(self)
        self.tick.timeout.connect(self.scan)
        self.delay=QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.scan)
        self.tick.start(2000)
        self.reload()
        doc.structure.connect(self.reconcile)

    def stop(self):
        self.tick.stop()
        self.delay.stop()
        for job in self.jobs.values():
            job.cancel()
        self.jobs.clear()
        paths=self.watcher.files()+self.watcher.directories()
        if paths:
            self.watcher.removePaths(paths)

    def reload(self):
        self.settings.sync()
        self.links.clear()
        self.pending.clear()
        self.seen.clear()
        for uid in self.settings.childKeys():
            try:
                config=json.loads(self.settings.value(uid))
                if isinstance(config,dict) and Path(config["path"]).is_absolute() and config.get("base"):
                    self.links[uid]=config
            except (ValueError,KeyError,TypeError):
                continue
        self.reconcile()

    def reconcile(self):
        active={k for k in self.links if self.available(k)}
        self.pending={k:v for k,v in self.pending.items() if k in active}
        self.seen={k:v for k,v in self.seen.items() if k in active}
        self.watch()
        self.notify()
        self.delay.start(350)

    def available(self,uid):
        return uid in self.links and self.doc.book.items.get(uid,{}).get("kind")=="table"

    def watch(self):
        paths=set()
        for key,cfg in self.links.items():
            if self.available(key):
                path=Path(cfg["path"])
                paths.update(str(p) for p in (path,path.parent) if p.exists())
        old=set(self.watcher.files()+self.watcher.directories())
        if old-paths:
            self.watcher.removePaths(list(old-paths))
        if paths-old:
            self.watcher.addPaths(list(paths-old))

    def changed(self,path):
        for k,c in self.links.items():
            if Path(c["path"])==Path(path):
                self.seen.pop(k,None)
        self.delay.start(500)

    def notify(self):
        if self.host.active is self.doc:
            self.host.source_status()
        if self.doc.node:
            self.doc.node.setForeground(0,QBrush(Qt.GlobalColor.darkYellow) if self.pending else QBrush())

    def remember(self,uid,config):
        self.settings.setValue(uid,json.dumps(config,ensure_ascii=False))
        self.settings.sync()
        if self.settings.status()!=QSettings.Status.NoError:
            raise OSError("无法保存本机关联设置")
        self.links[uid]=config

    def forget(self,uid):
        self.settings.remove(uid)
        self.settings.sync()
        if self.settings.status()!=QSettings.Status.NoError:
            raise OSError("无法解除本机关联，下次启动前请检查设置目录")
        self.links.pop(uid,None)
        self.pending.pop(uid,None)
        self.seen.pop(uid,None)
        self.reconcile()

    def blocked(self,uid):
        d=self.doc
        return (d.running() or d.ai_busy or d.live.conflict or
                QAbstractItemView.state(d.pages[uid].surface())==QAbstractItemView.State.EditingState)

    def apply(self,uid,config,state,version):
        d=self.doc
        if self.blocked(uid) or stamp(config["path"])!=version:
            raise ValueError("文件已变化、项目冲突或任务未结束，请稍后重新预览")
        grid=d.pages[uid]
        if grid.kind!=config["kind"]:
            raise ValueError("表格类型发生变化")
        self.remember(uid,dict(config,base=digest(state)))
        grid.commit(*state)
        self.seen[uid]=version
        self.pending.pop(uid,None)
        self.watch()
        self.notify()

    def evaluate(self,uid,config,state,version):
        grid=self.doc.pages[uid]
        if digest(grid.state)==digest(state):
            self.pending.pop(uid,None)
            self.remember(uid,dict(config,base=digest(state)))
        elif digest(grid.state)!=config["base"]:
            self.pending[uid]="本地与源文件均有变化"
        elif grid.state[0]!=state[0] or len(grid.state[1])!=len(state[1]):
            self.pending[uid]="列名或行列数有变化"
        elif not config.get("auto") or self.doc.dirty or self.blocked(uid) or QApplication.activeModalWidget():
            self.pending[uid]="外部更新待核对"
        else:
            self.apply(uid,config,state,version)
            if self.host.active is self.doc:
                self.host.statusBar().showMessage("已刷新外部数据 · "+self.doc.book.items[uid]["name"],5000)
        self.seen[uid]=version

    def scan(self):
        if not self.links:
            return
        for uid,config in list(self.links.items()):
            if not self.available(uid):
                continue
            self.settings.sync()
            if not self.settings.contains(uid):
                self.links.pop(uid,None)
                self.pending.pop(uid,None)
                self.seen.pop(uid,None)
                self.notify()
                continue
            if self.settings.value(uid)!=json.dumps(config,ensure_ascii=False):
                self.pending[uid]="其他窗口已更改关联，请重新打开项目确认"
                self.notify()
                continue
            job=self.jobs.get(uid)
            if job:
                if not job.done():
                    continue
                self.jobs.pop(uid,None)
                if job.source is not config:
                    continue
                try:
                    state,version=job.result()
                    if stamp(config["path"])==version:
                        self.evaluate(uid,config,state,version)
                except Exception as exc:
                    self.pending[uid]="读取失败 · "+str(exc)[:160]
                    if isinstance(exc,ValueError):
                        self.seen[uid]=job.version
                    else:
                        self.seen.pop(uid,None)
                self.notify()
                continue
            try:
                current=stamp(config["path"])
            except OSError:
                self.pending[uid]="外部文件不可用，保留原数据"
                self.seen.pop(uid,None)
                self.notify()
                continue
            if current!=self.seen.get(uid):
                job=POOL.submit(read_stable,config)
                job.source=config
                job.version=current
                self.jobs[uid]=job
        if self.jobs:
            self.delay.start(180)
        self.watch()

    def open(self):
        uid=self.doc.book.lineage(self.doc.current)[0]
        if self.pending and uid not in self.pending:
            uid=next(iter(self.pending))
        dialog=SourceDialog(self,uid)
        dialog.exec()
        dialog.deleteLater()


class SourceDialog(QDialog):
    def __init__(self,sources,uid):
        super().__init__(sources.host)
        self.sources=sources
        self.doc=sources.doc
        self.setWindowTitle("外部数据 · 只读关联")
        self.resize(750,570)
        box=QVBoxLayout(self)
        form=QFormLayout()
        box.addLayout(form)
        self.target=QComboBox()
        for k,obj in self.doc.book.items.items():
            if obj["kind"]=="table":
                self.target.addItem(("● " if k in sources.pending else "")+obj["name"],k)
        self.target.setCurrentIndex(max(0,self.target.findData(uid)))
        form.addRow("项目内数据表",self.target)
        self.file=QLabel()
        self.file.setTextFormat(Qt.TextFormat.PlainText)
        self.file.setWordWrap(True)
        pick=QPushButton("选择 Excel / CSV / TSV")
        pick.clicked.connect(self.choose)
        form.addRow(pick,self.file)
        self.sheet=QComboBox()
        self.delimiter=QComboBox()
        self.encoding=QComboBox()
        self.encoding.addItems(["utf-8-sig","gb18030","utf-16"])
        for title,sep in [("逗号",","),("Tab","\t"),("分号",";")]:
            self.delimiter.addItem(title,sep)
        form.addRow("工作表",self.sheet)
        form.addRow("分隔符",self.delimiter)
        form.addRow("文本编码",self.encoding)
        self.header=QCheckBox("首行为列名")
        self.auto=QCheckBox("允许自动更新干净项目（结构变化仍需确认）")
        form.addRow(self.header,self.auto)
        self.info=QLabel()
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setWordWrap(True)
        box.addWidget(self.info)
        self.grid=QTableWidget(0,4)
        self.grid.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.grid.setHorizontalHeaderLabels(["数据行","列","项目原值","源文件值"])
        self.grid.horizontalHeader().setStretchLastSection(True)
        box.addWidget(self.grid)
        buttons=QHBoxLayout()
        box.addLayout(buttons)
        for text,fn in [("解除关联",self.unlink),("检查差异",self.preview),("关联并应用",self.confirm),("取消",self.reject)]:
            button=QPushButton(text)
            button.clicked.connect(fn)
            buttons.addWidget(button)
            if text=="解除关联":
                self.unlink_button=button
            if text=="关联并应用":
                self.apply_button=button
        for field in (self.sheet,self.delimiter,self.encoding):
            field.currentIndexChanged.connect(self.invalidate)
        self.header.toggled.connect(self.invalidate)
        self.target.currentIndexChanged.connect(self.load)
        self.load()

    def invalidate(self):
        self.grid.setRowCount(0)
        self.info.setText("请检查差异。应用会替换所选表，且可用 Ctrl+Z 撤销。")
        self.apply_button.setEnabled(False)

    def load(self):
        self.uid=self.target.currentData()
        cfg=self.sources.links.get(self.uid,{})
        self.unlink_button.setEnabled(bool(cfg))
        self.header.setChecked(cfg.get("first_header",True))
        self.auto.setChecked(cfg.get("auto",False))
        self.encoding.setCurrentText(cfg.get("encoding","utf-8-sig"))
        self.set_path(cfg.get("path",""),cfg)

    def choose(self):
        path,_=QFileDialog.getOpenFileName(self,"选择数据文件","","Table (*.xlsx *.csv *.tsv *.txt)")
        if path:
            self.set_path(str(Path(path).resolve()),{})

    def set_path(self,path,cfg):
        self.file.setText(path)
        self.sheet.clear()
        excel=Path(path).suffix.lower()==".xlsx"
        self.sheet.setEnabled(excel)
        self.delimiter.setEnabled(not excel)
        self.encoding.setEnabled(not excel)
        sep=cfg.get("delimiter","\t" if Path(path).suffix.lower() in (".tsv",".txt") else ",")
        self.delimiter.setCurrentIndex(self.delimiter.findData(sep))
        self.invalidate()
        if not path:
            return
        if excel:
            try:
                self.sheet.addItems(sheets(path))
                if cfg:
                    self.sheet.setCurrentIndex(self.sheet.findText(cfg["sheet"]))
            except Exception as exc:
                self.info.setText(str(exc))
                return
        self.preview()

    def preview(self):
        self.invalidate()
        grid=self.doc.pages[self.uid]
        try:
            if self.sheet.isEnabled() and self.sheet.currentIndex()<0:
                raise ValueError("原工作表不存在，请重新选择")
            self.cfg=dict(path=self.file.text(),kind=grid.kind,sheet=self.sheet.currentText(),
                          first_header=self.header.isChecked(),current_headers=grid.state[0],
                          delimiter=self.delimiter.currentData(),encoding=self.encoding.currentText())
            self.state,self.version=read_stable(self.cfg)
            self.before=digest(grid.state)
            self.count,examples=changes(grid.state,self.state)
            self.grid.setRowCount(len(examples))
            for i,row in enumerate(examples):
                for j,v in enumerate(row):
                    self.grid.setItem(i,j,QTableWidgetItem(v))
            downstream=len(list(self.doc.book.affected(self.uid)))-1
            reason=self.sources.pending.get(self.uid,"")
            self.info.setText(f"{reason}   {grid.kind} · {len(self.state[1])} 行 × {len(self.state[0])} 列 · "
                              f"{self.count} 格变化（最多列出 150 格） · 影响 {downstream} 个下游对象")
            self.apply_button.setEnabled(True)
        except Exception as exc:
            self.info.setText("未更新 · "+str(exc)[:240])

    def confirm(self):
        try:
            if self.before!=digest(self.doc.pages[self.uid].state):
                raise ValueError("项目数据已更改，请重新检查差异")
            self.sources.apply(self.uid,dict(self.cfg,auto=self.auto.isChecked()),self.state,self.version)
            self.accept()
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,"关联未应用",str(exc))

    def unlink(self):
        try:
            self.sources.forget(self.uid)
            self.accept()
        except OSError as exc:
            QMessageBox.warning(self,"未解除",str(exc))
