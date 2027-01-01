"""Graph-local controls and a coalescing queue for the isolated drawing process."""
import json
from copy import deepcopy
from fine_controls import FineControls
from style_transfer import StyleBar
from inspector import Section
from PySide6.QtGui import QShortcut
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QHBoxLayout,QSizePolicy
from pathlib import Path
import shutil
import tempfile

from PySide6.QtCore import QProcess,QTimer,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QWidget,QComboBox,QCheckBox,QFormLayout,QLabel,
                               QLineEdit,QSpinBox,QPushButton)
from analyze import python_path
from press import printed,physical
from graph_style import THEMES,views,resolve


class GraphPanel(QWidget):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        self.loading = True
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.note)
        from preflight import graph_checks,show_report
        self.proof = QPushButton("投稿检查")
        self.proof.clicked.connect(lambda:show_report(self,graph_checks(doc)))
        form.addRow(self.proof)
        self.undo = QPushButton("撤销")
        self.redo = QPushButton("重做")
        self.undo.setToolTip("撤销此图外观 Ctrl+Z")
        self.redo.setToolTip("重做此图外观 Ctrl+Y / Ctrl+Shift+Z")
        self.undo.clicked.connect(lambda:self.travel("undo"))
        self.redo.clicked.connect(lambda:self.travel("redo"))
        history = QHBoxLayout()
        history.addWidget(self.undo)
        history.addWidget(self.redo)
        form.addRow(history)
        from group_layers import Layers
        self.layers = Layers(self)
        form.addRow(self.layers)
        from hybrid_ui import edit
        self.hybrid = QPushButton("SVG 与自定义图层…")
        self.hybrid.clicked.connect(lambda:edit(self))
        form.addRow(self.hybrid)
        self.styles = StyleBar(self)
        form.addRow(self.styles)
        outer = form
        self.base = Section("基本外观",form=True)
        outer.addRow(self.base)
        form = self.base.content
        self.title = QLineEdit()
        self.title.setMaxLength(64)
        self.title.setPlaceholderText("可选标题")
        form.addRow("标题",self.title)
        self.view = QComboBox()
        self.theme = QComboBox()
        for key,title in THEMES.items():
            self.theme.addItem(title,key)
        form.addRow("图型",self.view)
        form.addRow("配色",self.theme)
        self.sizes = {}
        for key,name in (("font","字号"),("stroke","线宽"),("marker","点大小")):
            spin = QSpinBox()
            spin.setRange(60,160)
            spin.setSingleStep(5)
            spin.setSuffix(" %")
            form.addRow(name,spin)
            spin.valueChanged.connect(self.changed)
            self.sizes[key] = spin
        self.grid = QCheckBox("显示参考网格")
        form.addRow(self.grid)
        self.fine = FineControls(self)
        self.details = Section("元素与出版")
        self.details.content.addWidget(self.fine)
        outer.addRow(self.details)
        for widget in self.findChildren(QWidget):
            widget.installEventFilter(self)
        reset = QPushButton("恢复此图原始外观")
        reset.installEventFilter(self)
        outer.addRow(reset)
        self.title.textChanged.connect(self.changed)
        self.theme.currentIndexChanged.connect(self.changed)
        self.view.currentIndexChanged.connect(self.changed)
        self.grid.toggled.connect(self.changed)
        reset.clicked.connect(self.reset)
        self.delay = QTimer(self,singleShot=True)
        self.delay.timeout.connect(self.draw)
        self.timeout = QTimer(self,singleShot=True)
        self.timeout.timeout.connect(self.abort)
        self.finish = QTimer(self,singleShot=True)
        self.finish.timeout.connect(self.commit)
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.receive)
        self.proc.finished.connect(self.exited)
        self.proc.errorOccurred.connect(self.failed)
        self.job = None
        self.waiting = {}
        self.hide()

    def bind(self,obj,analysis,report):
        plan = analysis.get("plan",{})
        method = plan.get("method")
        style = resolve(obj,plan)
        self.loading = True
        self.title.setText(style["title"])
        self.view.clear()
        if views(method):
            from chart_choices import choices
            table = self.doc.book.items.get(analysis.get("source"),{})
            for key,name in choices(plan,table,report.tables).items():
                self.view.addItem(name,key)
        self.base.content.setRowVisible(self.view, bool(self.view.count()))
        self.view.setCurrentIndex(self.view.findData(style["view"]))
        self.theme.setCurrentIndex(self.theme.findData(style["theme"]))
        for k,spin in self.sizes.items():
            spin.setValue(style[k])
        self.base.content.setRowVisible(self.sizes["marker"],method not in ("factorial","pearson","spearman","cluster"))
        self.grid.setChecked(style["grid"])
        plot = self.doc.plot
        if not hasattr(plot,"has_shortcuts"):
            for key,btn in (("Ctrl+Z",self.undo),("Ctrl+Y",self.redo),("Ctrl+Shift+Z",self.redo)):
                short = QShortcut(key,plot)
                short.setContext(Qt.ShortcutContext.WidgetShortcut)
                short.activated.connect(btn.click)
            plot.has_shortcuts = True
        plot.panel = self
        identities = tuple((e["group"],e["role"],e.get("uid")) for e in
                           style.get("fine",{}).get("native",{}).get("extra",[]))
        if getattr(plot,"copy_ids",identities)!=identities:
            plot.fixed_selection.clear()
        plot.copy_ids = identities
        self.fine.bind(style,plan,report,plot)
        groups = self.fine.group
        names = [groups.itemText(i) for i in range(groups.count())]
        self.hybrid.setVisible(True)
        self.layers.has_sig = method in ("games","tukey") or plan.get("annotation") in ("letters","brackets")
        self.layers.bind(dict(obj,appearance=style),names if method in (None,"games","tukey","welch","oneway","welch_anova") else [])
        self.loading = False
        self.show()
        self.setEnabled(not plan or bool(report.snapshot))
        self.status()

    def status(self):
        doc = self.doc
        obj = doc.book.items[doc.current]
        if obj["kind"]!="graph":
            return
        page = doc.pages[doc.current]
        plan = doc.book.items[obj["source"]].get("plan")
        ready = bool(plan and doc.results.snapshot and
                     ("appearance" not in obj or page.rendered is not None))
        doc.export_graph.setEnabled(ready)
        publication = printed(obj.get("appearance")) or obj["style"] in ("box","violin","raincloud")
        spec = physical(obj.get("appearance",{}))
        doc.save_figure.setVisible(bool(plan or publication))
        doc.sections["export"].setVisible(bool(plan or publication))
        doc.save_figure.setEnabled(ready if plan else page.rendered is not None)
        for name in ("font","stroke"):
            locked = name+"_pt" in spec
            self.sizes[name].setEnabled(not locked)
            self.sizes[name].setToolTip("出版设置中的绝对值优先" if locked else "")
        self.undo.setEnabled(page.history.can_undo)
        self.redo.setEnabled(page.history.can_redo)
        self.note.setText(page.graph_message or "仅修改此图 · 分析结果保持不变")
        from preflight import graph_checks
        self.proof.setText(f"投稿检查 · {len(graph_checks(doc))} 项提示")

    def eventFilter(self,widget,event):
        if event.type() in (QEvent.Type.ShortcutOverride,QEvent.Type.KeyPress):
            ctrl = Qt.KeyboardModifier.ControlModifier
            if event.modifiers() in (ctrl,ctrl|Qt.KeyboardModifier.ShiftModifier) and event.key() in (Qt.Key.Key_Z,Qt.Key.Key_Y):
                event.accept()
                if event.type()==QEvent.Type.KeyPress:
                    (self.undo if event.key()==Qt.Key.Key_Z and event.modifiers()==ctrl else self.redo).click()
                return True
        return super().eventFilter(widget,event)

    def travel(self,direction):
        doc = self.doc
        obj = doc.book.items[doc.current]
        doc.book.put(getattr(doc.plot.history,direction)(obj))
        doc.update_branch(doc.current)

    def changed(self,*_,merge=None):
        if self.loading:
            return
        doc = self.doc
        obj = doc.book.items[doc.current]
        if obj["kind"]!="graph":
            return
        style = dict(title="".join(c for c in self.title.text() if c.isprintable()),
                     view=self.view.currentData() or "original",theme=self.theme.currentData(),
                     grid=self.grid.isChecked(),**{k:v.value() for k,v in self.sizes.items()})
        if self.fine.data:
            style["fine"] = deepcopy(self.fine.data)
            if self.sender() is self.view:
                for field in ("moves","labels","layers","native"):
                    self.fine.data.pop(field,None)
                    style["fine"].pop(field,None)
            if self.sender() is self.view and ("ma" in (style["view"],obj.get("appearance",{}).get("view"))):
                style["fine"].pop("axes",None)
        if self.sender() is self.title:
            merge = "title"
        for key,spin in self.sizes.items():
            if self.sender() is spin:
                merge = key
        self.apply_change(dict(obj,appearance=style),merge,refresh=self.sender() is self.view)

    def apply_change(self,item,merge=None,refresh=False):
        doc = self.doc
        obj = doc.book.items[doc.current]
        if item==obj:
            return
        doc.book.put(item)
        doc.plot.history.record(obj,item,merge)
        if refresh:
            doc.update_branch(doc.current)
            return
        doc.mark()
        doc.redraw([doc.current])
        self.status()

    def reset(self):
        doc = self.doc
        item = doc.book.items[doc.current].copy()
        item.pop("appearance",None)
        if "plan" not in doc.book.items[item["source"]]:
            item.update(style="dot",points=True)
        self.apply_change(item,refresh=True)

    def inspect(self,item):
        kind,key,_,_ = item
        if kind=="native":
            from native_ui import Editor
            return Editor(self,key).exec()
        if kind=="hybrid":
            from hybrid_ui import edit
            return edit(self,int(key))
        doc = self.doc
        host = self.window()
        if hasattr(host,"visibility"):
            host.visibility[-1].setChecked(True)
        doc.side.setCurrentIndex(0)
        fine = self.fine
        target = {"axis":0,"group":1,"error":2,"sig":3,"point":4,"text":5}.get(kind)
        if kind=="title":
            self.base.expand()
            doc.side.widget(0).highlight("base")
            widget = self.title
            widget.selectAll()
        else:
            self.details.expand()
            index = fine.section.findData(target)
            if index<0:
                index = fine.section.findData(5)
            fine.section.setCurrentIndex(index)
            doc.side.widget(0).highlight(fine.section.currentData())
            if kind=="axis":
                fine.axis.setCurrentIndex(fine.axis.findData(key))
            elif kind=="group":
                fine.group.setCurrentText(key)
            elif kind=="point":
                fine.symbols.scope.setCurrentIndex(max(0,fine.symbols.scope.findData(key)))
            fine.positions.bind(doc.plot,key)
            widget = fine.section
        widget.setFocus()
        doc.side.widget(0).ensureWidgetVisible(widget,10,80)
        doc.side.widget(0).reveal(self.base if kind=="title" else self.details)

    def move_label(self,item,dx,dy):
        key = item[1]
        moves = self.fine.data.get("moves",{}).copy()
        keys = {h[1] for h in self.doc.plot.selected_hits()}
        for marker in (keys if key in keys else {key}):
            x,y = moves.get(marker,[0,0])
            moves[marker] = [round(max(-1,min(1,v)),7) for v in (x+dx,y+dy)]
        self.fine.set_value("moves",moves)
        self.fine.positions.bind(self.doc.plot,key)

    def ensure_map(self,page):
        doc = self.doc
        if page.hits or page.external is None or page.external.isNull() or page is not doc.plot:
            return False
        if page.render_key is None:
            obj = doc.book.items[doc.current]
            if not doc.results.snapshot or "appearance" in obj:
                return False
            source = obj["source"]
            style = resolve(obj,doc.book.items[source]["plan"])
            page.render_key = (source,doc.results.snapshot["sha256"],style,"map")
            self.waiting[doc.current] = (page,page.render_key)
            page.graph_message = "正在定位画布元素…"
            self.status()
            self.delay.start(40)
        return True

    def describe(self,uid,result,error):
        page = self.doc.pages[uid]
        obj = self.doc.book.items[uid]
        style = obj.get("appearance")
        groups,problem = result
        if obj["style"] in ("box","violin","raincloud"):
            style = deepcopy(resolve(obj,{}))
            style.setdefault("fine",{}).setdefault("publication",{"dpi":300})
        if page.native_mode and not style:
            style = resolve(obj,{})
        if not problem and groups and len(groups)<=12 and (printed(style) or page.native_mode):
            payload = dict(groups=groups,error=error,points=obj["points"],chart=obj["style"])
            key = (obj["source"],json.dumps(payload,ensure_ascii=False,allow_nan=False),style)
            if page.native_mode and not printed(style):
                key = (*key,"native")
            if page.render_key==key:
                return
            page.clear_map()
            page.groups = groups
            page.error, page.points, page.style = error,obj["points"],obj["style"]
            page.problem = page.graph_message = "正在绘制出版图…"
            if page.last_source!=key[:2]:
                page.external = None
            page.rendered = None
            page.render_key = key
            page.last_source = key[:2]
            self.waiting[uid] = (page,key)
            self.delay.start(110)
            page.update()
        else:
            self.waiting.pop(uid,None)
            page.display(result,error,obj["points"],obj["style"],style)

    def request(self,uid,report):
        doc = self.doc
        page = doc.pages[uid]
        obj = doc.book.items[uid]
        source = obj["source"]
        style = resolve(obj,doc.book.items[source]["plan"])
        key = (source,report.snapshot["sha256"],style) if report.snapshot and "appearance" in obj else None
        if report.snapshot and page.native_mode and key is None:
            key = (source,report.snapshot["sha256"],style,"native")
        if key is not None and page.render_key==key:
            return
        page.clear_map()
        page.render_key = key
        page.rendered = None
        self.waiting.pop(uid,None)
        page.graph_message = ""
        if key is None:
            page.external = report.image
        else:
            if page.external is None or page.external.isNull() or page.last_source!=key[:2]:
                page.external = report.image
            page.graph_message = "正在绘制 · 完成后可导出"
            self.waiting[uid] = (page,key)
            self.delay.start(110)
        page.last_source = key[:2] if key else None

    def start(self):
        if self.proc.state()==QProcess.ProcessState.NotRunning:
            self.proc.start(str(python_path()),["-I","-X","utf8","-u",str(Path(__file__).with_name("graph_worker.py").resolve())])

    def warm(self):
        if self.job or self.proc.state()!=QProcess.ProcessState.NotRunning:
            return
        plan = self.doc.book.items[self.doc.analysis].get("plan")
        if plan and self.doc.results.snapshot:
            self.start()
            self.proc.write((json.dumps({"warm":plan["method"]})+"\n").encode())

    def draw(self):
        if self.job or not self.waiting:
            return
        uid = self.doc.current if self.doc.current in self.waiting else next(iter(self.waiting))
        page,key = self.waiting.pop(uid)
        if self.doc.pages.get(uid) is not page or key!=page.render_key:
            self.delay.start(0)
            return
        report = self.doc.pages[key[0]]
        tmp = tempfile.TemporaryDirectory()
        self.job = (uid,page,key,tmp)
        try:
            root = Path(tmp.name)
            (root/"appearance.json").write_text(json.dumps(key[2],ensure_ascii=False,indent=2),"utf8")
            if "plan" in self.doc.book.items[key[0]]:
                for name in ("request.json","data.csv","settings.json","analysis.json","comparisons.csv","estimates.csv"):
                    shutil.copyfile(Path(report.tmp.name)/name,root/name)
            else:
                (root/"description.json").write_text(key[1],"utf8")
            self.start()
            self.timeout.start(120000)
            message = dict(folder=tmp.name,style=key[2],editing=page.native_mode)
            self.proc.write((json.dumps(message)+"\n").encode())
        except OSError as exc:
            self.complete(str(exc))

    def receive(self):
        while self.proc.canReadLine():
            line = bytes(self.proc.readLine())
            try:
                result = json.loads(line)
                if result.get("preview"):
                    if self.job:
                        uid,page,key,tmp = self.job
                        if self.doc.pages.get(uid) is page and page.render_key==key:
                            page.hits = json.loads((Path(tmp.name)/"hits.json").read_text("utf8"))
                            slots = Path(tmp.name)/"slots.json"
                            page.drop_slots = json.loads(slots.read_text("utf8")) if slots.exists() else {}
                            pairs = Path(tmp.name)/"pairs.json"
                            page.comparisons = dict(json.loads(pairs.read_text("utf8")).values()) if pairs.exists() else {}
                            pending,page.pending = page.pending,None
                            if uid==self.doc.current:
                                self.fine.positions.bind(page)
                            img = QPixmap(str(Path(tmp.name)/"preview.png"))
                            marks = Path(tmp.name)/"marks.json"
                            if page.native_mode and marks.exists():
                                page.cancel_marks()
                                info = json.loads(marks.read_text("utf8"))
                                page.marks = {k:(x,u,rect,QPixmap(str(Path(tmp.name)/name))) for k,(x,u,rect,name) in info.items()}
                            if (len(key)==3 or key[-1]=="native") and not img.isNull():
                                page.external = img
                                page.update()
                                page.graph_message = "预览已更新 · 正在准备导出"
                                if self.doc.current==uid:
                                    self.status()
                            if len(key)==4:
                                self.commit()
                            else:
                                self.finish.start(200)
                            if pending and uid==self.doc.current and page.hits:
                                start,end = pending
                                if isinstance(end,str) and end=="click":
                                    from direct_edit import graph
                                    target = page.hit(start)
                                    if target:
                                        from canvas_view import MOVABLE
                                        page.chosen = {target[1]} if target[0] in MOVABLE else set()
                                        page.fixed_selection = set() if page.chosen else {tuple(target[:2])}
                                    graph(page,target,start)
                                elif end is None:
                                    page.select_at(start)
                                else:
                                    page.finish_move(start,end)
                        else:
                            self.commit()
                    continue
                self.complete("" if result["ok"] else result["error"],result.get("warning",""))
            except (OSError,ValueError,KeyError,TypeError):
                self.complete("无效的绘图响应")

    def commit(self):
        if self.job:
            uid,page,key,_ = self.job
            current = len(key)==3 and self.doc.pages.get(uid) is page and page.render_key==key
            self.proc.write(b"export\n" if current else b"skip\n")

    def complete(self,error,warning=""):
        if not self.job:
            return
        self.timeout.stop()
        self.finish.stop()
        uid,page,key,tmp = self.job
        self.job = None
        if self.doc.pages.get(uid) is page and page.render_key==key:
            if len(key)==4:
                page.render_key = key if key[-1]=="native" else None
                page.graph_message = ""
                if error:
                    page.graph_message = "无法定位元素 · "+error
                    page.pending = None
            elif not error:
                # Keep the 144 dpi preview for large publication files; export uses the original.
                name = "preview.png" if printed(key[2]) else "out.png"
                img = QPixmap(str(Path(tmp.name)/name))
                if img.isNull():
                    error = "无法读取预览"
                else:
                    page.external = img
                    page.rendered = tmp
                    page.problem = ""
            if len(key)==3:
                page.graph_message = "绘图失败，请调整或恢复外观 · "+error if error else warning
            if error and len(key)==3:
                page.external = QPixmap()
                page.problem = page.graph_message
            page.update()
            for layout_id in self.doc.book.layouts_for(uid):
                self.doc.pages[layout_id].update()
            if uid==self.doc.current:
                self.status()
        if self.waiting and not self.delay.isActive():
            self.delay.start(0)

    def failed(self,reason):
        if reason==QProcess.ProcessError.FailedToStart:
            self.complete("无法启动绘图环境")

    def exited(self,*_):
        if self.job:
            self.complete("绘图进程退出，请重试")

    def abort(self):
        self.proc.kill()

    def stop(self):
        self.delay.stop()
        self.finish.stop()
        self.timeout.stop()
        self.waiting.clear()
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(2000)
        self.job = None
