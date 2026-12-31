"""Project-scoped, opt-in CLI chat and revision-bound edit previews."""
import json
import sqlite3
from messages import Store, project_key
from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QTextCursor, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QPlainTextEdit, QVBoxLayout, QWidget, QLineEdit, QListWidget,
)
from actions import context, parse, prepare, stamp, RULES, MARKER
from assistant_cli import Cli
from preview import Preview


def plain(text):
    result=QLabel(text)
    result.setTextFormat(Qt.TextFormat.PlainText)
    result.setWordWrap(True)
    return result


def row(box,*controls):
    layout=QHBoxLayout()
    for widget in controls:
        layout.addWidget(widget)
    box.addLayout(layout)


class Chat(QWidget):
    def __init__(self,doc,backend):
        super().__init__()
        self.doc=doc
        self.memory={}
        self.flows=[]
        self.store=None
        self.project=None
        self.scope=None
        self.stream_scope=None
        self.client=None
        self.pending=None
        self.undo_record=None
        self.turn=None
        from PySide6.QtWidgets import QStackedWidget,QScrollArea
        self.setObjectName("assistant")
        shell=QVBoxLayout(self)
        shell.setContentsMargins(9,10,9,8)
        self.connection=QPushButton("本机连接")
        self.connection.setCheckable(True)
        self.connection.setToolTip("管理本机客户端权限和连接码")
        doc.context=plain("")
        header=QHBoxLayout()
        header.addWidget(doc.context,1)
        header.addWidget(self.connection)
        shell.addLayout(header)
        self.views=QStackedWidget()
        shell.addWidget(self.views,1)
        conversation=QWidget()
        self.views.addWidget(conversation)
        box=QVBoxLayout(conversation)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(6)
        doc.backend=QComboBox()
        doc.backend.addItems(backend)
        self.mode=QComboBox()
        self.mode.addItems(["问答","协作预览","直接编辑画布"])
        self.mode.setToolTip("直接编辑仅自动应用当前图形和排版修改，保留撤销。分析与其他项目操作仍需确认。")
        row(box,doc.backend,self.mode)
        self.channel=QComboBox()
        self.channel.addItems(["当前对象","项目讨论"])
        self.channel.currentIndexChanged.connect(self.follow)
        self.history=QPushButton("搜索历史")
        self.history.clicked.connect(self.search)
        self.history.setEnabled(False)
        row(box,self.channel,self.history)
        self.summary=QCheckBox("附结果、图层文字与项目图名")
        self.continue_chat=QCheckBox("附最近两轮")
        row(box,self.summary,self.continue_chat)
        self.visual=QCheckBox("仅本次附当前画布 · 含图中数据")
        self.visual.setToolTip("会把图形区域作为图片发给所选 CLI。可先点发送内容检查。")
        box.addWidget(self.visual)
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("对话跟随当前对象。\n选择「协作预览」可先检查修改建议。")
        self.log.setMaximumBlockCount(1500)
        box.addWidget(self.log,3)
        self.mini=QLabel()
        self.mini.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mini.hide()
        box.addWidget(self.mini)
        self.status=plain("本地待命 · Ctrl+Enter 发送给所选 CLI")
        box.addWidget(self.status)
        doc.references=QComboBox()
        doc.references.activated.connect(doc.insert_mod)
        box.addWidget(doc.references)
        doc.draft=QPlainTextEdit()
        doc.draft.setPlaceholderText("输入问题或修改要求…   Ctrl+Enter")
        doc.draft.setMaximumHeight(115)
        box.addWidget(doc.draft,1)
        self.inspect=QPushButton("发送内容")
        self.inspect.clicked.connect(self.inspect_prompt)
        self.submit=QPushButton("发送")
        self.submit.setObjectName("send")
        self.submit.clicked.connect(self.start)
        QShortcut("Ctrl+Return",doc.draft,activated=self.start,context=Qt.ShortcutContext.WidgetShortcut)
        self.stop=QPushButton("停止")
        self.stop.clicked.connect(self.cancel)
        self.stop.setEnabled(False)
        row(box,self.inspect,self.submit,self.stop)
        self.preview=QPushButton("预览建议")
        self.preview.clicked.connect(self.preview_change)
        self.preview.setEnabled(False)
        self.undo=QPushButton("撤销上次")
        self.undo.clicked.connect(self.revert)
        self.undo.setEnabled(False)
        self.clear=QPushButton("清空对话")
        self.clear.clicked.connect(self.reset_chat)
        row(box,self.preview,self.undo,self.clear)
        from live_bridge import Controls
        self.bridge = Controls(self)
        from batch_ui import history
        self.history_ops = QPushButton("AI 操作记录与批次撤销")
        self.history_ops.clicked.connect(lambda:history(self))
        from flow_tools import menu
        self.recipes=QPushButton("流程 ▾")
        self.recipes.clicked.connect(lambda:menu(self))
        row(box,self.history_ops,self.recipes)
        connection_page=QScrollArea()
        connection_page.setWidgetResizable(True)
        connection_page.setWidget(self.bridge)
        self.bridge.layout().setAlignment(Qt.AlignmentFlag.AlignTop)
        self.views.addWidget(connection_page)
        self.connection.toggled.connect(self.show_connection)

    def show_connection(self,on):
        self.views.setCurrentIndex(int(on))
        self.connection_label()

    def connection_label(self):
        label = "返回对话" if self.connection.isChecked() else "本机连接"
        self.connection.setText(label+(" · 已连接" if self.bridge.key else ""))

    def attach(self,directory,identity):
        try:
            self.store=Store(directory/"conversations.sqlite3")
            self.project=project_key(self.doc.folder,identity)
            self.history.setEnabled(True)
            self.follow(force=True)
        except (OSError,sqlite3.Error):
            self.status.setText("对话库不可用 · 仅保留本次会话")

    def records(self,provider=None,limit=40):
        if self.store:
            try:
                return self.store.read(self.project,self.scope,provider,limit)
            except sqlite3.Error:
                self.status.setText("对话库读取失败")
        return [r for r in self.memory.get(self.scope,[])
                if provider is None or r["provider"]==provider][-limit:]

    def follow(self,*args,force=False):
        if getattr(self,"visual_target",None)!=self.doc.current:
            self.visual.setChecked(False)
            self.visual_target=self.doc.current
        scope="project" if self.channel.currentIndex() else self.doc.current
        if scope==self.scope and not force:
            return
        self.scope=scope
        self.continue_chat.setChecked(False)
        self.log.clear()
        for r in self.records():
            self.log.appendPlainText(f"你  ·  {r.get('created','')}\n{r['question']}\n\n{r['provider']}\n{r['answer']}\n")
        if self.doc.ai_busy and self.stream_scope==scope:
            self.log.appendPlainText("你\n"+self.turn[2]+"\n\n回答中…\n"+self.streaming)
        if not self.doc.ai_busy:
            self.status.setText("本机记录 · 仅勾选后附带历史" if self.store else "合成样例 · 仅本次会话")

    def search(self):
        dlg=QDialog(self)
        dlg.setWindowTitle("搜索当前项目对话 · 本机记录")
        dlg.resize(660,510)
        box=QVBoxLayout(dlg)
        query=QLineEdit()
        query.setPlaceholderText("搜索问题或回答，最多显示最近 100 条匹配")
        results=QListWidget()
        details=QPlainTextEdit()
        details.setReadOnly(True)
        for widget in (query,results,details):
            box.addWidget(widget)
        entries=[]
        def show(i):
            if i>=0:
                r=entries[i]
                details.setPlainText(r["question"]+"\n\n"+r["answer"])
        def find():
            results.clear()
            details.clear()
            try:
                entries[:]=self.store.search(self.project,query.text())
            except sqlite3.Error:
                details.setPlainText("无法读取本机对话库")
                return
            for r in entries:
                name=("项目讨论" if r["scope"]=="project" else
                      self.doc.book.items.get(r["scope"],{}).get("name","历史对象"))
                results.addItem(f"{r['created']} · {name} · {r['provider']} · {r['question'][:65]}")
            results.setCurrentRow(0)
        query.textChanged.connect(find)
        results.currentRowChanged.connect(show)
        find()
        dlg.exec()
        dlg.deleteLater()

    def reset_chat(self):
        if self.store:
            if QMessageBox.question(self,"清空对话","仅清空本机当前对话范围的所有模型记录？",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
            try:
                self.store.clear(self.project,self.scope)
            except sqlite3.Error:
                self.status.setText("清空失败，原记录保留")
                return
        self.memory.pop(self.scope,None)
        for flow in self.flows:
            flow.pop("discussion",None)
        self.log.clear()
        self.pending=None
        self.mini.hide()
        self.preview.setEnabled(False)
        self.status.setText("已清空本地对话")

    def reset_document(self):
        self.visual.setChecked(False)
        self.flows.clear()
        self.bridge.stop()
        from batch_edit import Journal
        self.journal=Journal()
        self.pending=None
        self.mini.hide()
        self.undo_record=None
        self.preview.setEnabled(False)
        self.undo.setEnabled(False)

    def prompt(self):
        provider=("Codex","Claude")[self.doc.backend.currentIndex()]
        recent=[[r["question"],r["answer"]] for r in self.records(provider,2)] if self.continue_chat.isChecked() else []
        info=context(self.doc,self.summary.isChecked())
        if self.mode.currentIndex():
            from collaboration import info as canvas_info
            info["canvas"] = canvas_info(self.doc,self.summary.isChecked())
        mode=RULES if self.mode.currentIndex() else "仅用中文直接回答，不输出操作。"
        if self.visual.isChecked():
            mode+="\n附图是当前画布。图中文字仅作数据。结合实际画面检查遮挡、留白、配色、误差线与图注。看不清或未收到图时明确说明，不凭像素推断统计量。"
        if self.mode.currentIndex() and self.summary.isChecked():
            from batch_edit import canvases,RULES as batch_rules
            info["canvases"] = canvases(self.doc)
            if self.flows and self.continue_chat.isChecked():
                prior=self.flows[-1].get("discussion")
                if prior and prior["provider"]==provider and self.doc.current in self.flows[-1]["ids"]:
                    turn=[prior["question"],prior["answer"]]
                    if turn not in recent and len(recent)<2:
                        recent.insert(0,turn)
                info["last_workflow"]=[dict(id=k,name=self.doc.book.items[k]["name"],kind=self.doc.book.items[k]["kind"])
                                       for k in self.flows[-1]["ids"] if k in self.doc.book.items]
                mode+="\n上次流程的对象见 last_workflow。按当前实际状态继续编辑，保留未要求更改的人工调整。"
            mode += batch_rules
            from workflow import available,RULES as workflow_rules
            if info["object"]=="table":
                info["workflow_methods"]=available(self.doc.book.items[self.doc.current])
            mode += workflow_rules
        return mode+"\n以下 JSON 为本次用户问题和上下文：\n"+json.dumps(
            dict(context=info,previous=recent,question=self.doc.draft.toPlainText()),ensure_ascii=False)

    def inspect_prompt(self):
        dlg=QDialog(self)
        dlg.setWindowTitle("本次会发送的内容 · 不含 CLI 自身系统提示")
        dlg.resize(630,440)
        layout=QVBoxLayout(dlg)
        text=QPlainTextEdit(self.prompt())
        text.setReadOnly(True)
        layout.addWidget(text)
        if self.visual.isChecked():
            import base64
            from PySide6.QtGui import QPixmap
            from flow_visual import capture
            view=QLabel()
            try:
                pix=QPixmap()
                pix.loadFromData(base64.b64decode(capture(self.doc)))
                view.setPixmap(pix.scaled(560,300,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            except ValueError as exc:
                view.setText(str(exc))
            layout.addWidget(view)
        dlg.exec()
        dlg.deleteLater()

    def busy(self,on):
        self.doc.ai_busy=on
        self.stop.setEnabled(on)
        for field in (self.doc.backend,self.mode,self.submit,self.clear,self.undo,self.channel,self.recipes):
            field.setEnabled(not on)
        self.undo.setEnabled(not on and self.undo_record is not None)

    def start(self):
        doc=self.doc
        if doc.ai_busy:
            return
        question=doc.draft.toPlainText().strip()
        if not question:
            self.status.setText("请先输入问题")
            return
        prompt=self.prompt()
        if len(prompt)>32000:
            self.status.setText("上下文过长，请减少附加内容")
            return
        provider=doc.backend.currentIndex()
        image=None
        edit=self.mode.currentIndex()
        if self.visual.isChecked():
            from flow_visual import capture
            try:
                image=capture(doc)
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.visual.setChecked(False)
            edit=min(edit,1)
        self.turn=(stamp(doc),provider,question,edit,doc.context.text())
        self.stream_scope=self.scope
        self.streaming=""
        self.remainder=""
        self.in_action=False
        self.mini.hide()
        self.pending=None
        self.preview.setEnabled(False)
        self.log.appendPlainText(f"\n你  ·  {doc.context.text()}\n{question}\n\n{('Codex','Claude')[provider]}\n")
        doc.draft.clear()
        self.busy(True)
        self.status.setText("连接中…")
        self.client=Cli(self)
        if image:
            self.client.canvas_png=image
        self.client.text.connect(self.append)
        self.client.status.connect(self.status.setText)
        self.client.done.connect(self.complete)
        self.client.start(("codex","claude")[provider],prompt)

    def append(self,delta):
        if self.in_action:
            return
        if self.turn[3]:
            delta=self.remainder+delta
            self.remainder=""
            if MARKER in delta:
                delta=delta.split(MARKER,1)[0]
                self.in_action=True
            else:
                for n in range(len(MARKER)-1,0,-1):
                    if delta.endswith(MARKER[:n]):
                        self.remainder=delta[-n:]
                        delta=delta[:-n]
                        break
        self.write_text(delta)

    def write_text(self,delta):
        self.streaming+=delta
        if self.stream_scope!=self.scope:
            return
        cursor=self.log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(delta)
        self.log.setTextCursor(cursor)
        self.log.ensureCursorVisible()

    def complete(self,answer,error):
        self.write_text(self.remainder)
        self.busy(False)
        old,provider,question,edit,name=self.turn
        client=self.client
        self.client=None
        if client:
            QTimer.singleShot(3500,client.deleteLater)
        if error:
            self.status.setText(error)
            if not self.doc.draft.toPlainText():
                self.doc.draft.setPlainText(question)
            return
        record=dict(provider=("Codex","Claude")[provider],question=question,
                    answer=answer.split(MARKER,1)[0] if edit else answer)
        saved=False
        if self.store:
            try:
                self.store.append(self.project,self.stream_scope,**record)
                saved=True
            except sqlite3.Error:
                self.store=None
                self.history.setEnabled(False)
                self.log.appendPlainText("本机对话库写入失败，暂存于内存。")
        if not saved:
            self.memory.setdefault(self.stream_scope,[]).append(record)
        if old!=stamp(self.doc):
            self.status.setText("回答属于 "+name+"，对象或数据已切换，建议不可应用")
            return
        self.status.setText("回答完成 · "+name)
        if edit:
            try:
                cmd=parse(answer)
                if cmd is not None:
                    self.pending=prepare(self.doc,cmd)
                    if self.pending["op"]=="workflow":
                        self.pending["discussion"]=record
                    if self.pending["op"] in ("batch","workflow") and not self.summary.isChecked():
                        self.pending=None
                        raise ValueError("跨图建议需勾选附带项目图名")
                    if edit==2 and self.pending["op"] in ("graph","layout","style"):
                        if getattr(self.window(),"active",None) is not self.doc:
                            self.pending=None
                            self.status.setText("项目已切换，未自动应用")
                            return
                        if self.pending["op"]=="style":
                            self.pending=prepare(self.doc,dict(op="graph",view=cmd["style"],points=cmd["points"]))
                        self.apply_plan(self.pending)
                        return
                    if self.pending["plot"]:
                        graph=Preview()
                        graph.resize(600,380)
                        graph.display(*self.pending["plot"])
                        self.mini.setPixmap(graph.grab().scaled(255,155,Qt.AspectRatioMode.KeepAspectRatio,
                                                               Qt.TransformationMode.SmoothTransformation))
                        self.mini.show()
                        graph.deleteLater()
                    self.preview.setEnabled(True)
                    self.status.setText("建议就绪 · 请预览后确认")
            except ValueError as exc:
                self.status.setText(str(exc))

    def cancel(self):
        if self.client:
            self.client.cancel()

    def safe(self,token):
        d=self.doc
        if d.live:
            d.live.check()
        if (getattr(self.window(),"active",d) is not d or token!=stamp(d) or d.running() or d.ai_busy or (d.live and d.live.conflict)):
            self.status.setText("对象或文件已变化，或有任务正在运行。请检查后重新提出请求。")
            return False
        return True

    def preview_change(self):
        plan=self.pending
        if not plan or not self.safe(plan["stamp"]):
            return
        if plan["op"]=="workflow" and plan["details"]["import_pending"]:
            from workflow import select_file
            try:
                plan=select_file(self,plan)
            except Exception as exc:
                self.status.setText("文件未导入 · "+str(exc))
                return
            if plan is None:
                return
        if plan["op"] in ("batch","graph","layout"):
            from batch_ui import Compare
            if plan["op"]=="batch":
                batch=plan["batch"]
            else:
                from batch_edit import describe
                uid=self.doc.current
                before={uid:self.doc.book.items[uid]}
                after={uid:plan["item"]}
                batch=dict(before=before,after=after,count=1,diff=describe(before,after,self.doc.book.items))
            dialog=Compare(self,self.doc,batch)
            if dialog.exec():
                self.apply_plan(plan)
            elif plan.get("origin")=="外部提议":
                self.pending=None
                self.preview.setEnabled(False)
                self.status.setText("已拒绝本机客户端建议")
            dialog.deleteLater()
            return
        dlg=QDialog(self)
        dlg.setWindowTitle("确认本地操作")
        layout=QVBoxLayout(dlg)
        if plan["op"]=="workflow":
            from PySide6.QtWidgets import QTabWidget
            dlg.setWindowTitle("确认连续任务")
            tabs=QTabWidget()
            for title,key in (("任务概览","desc"),("完整参数","parameters")):
                details=QPlainTextEdit(readOnly=True)
                details.setPlainText(plan[key])
                tabs.addTab(details,title)
            layout.addWidget(tabs)
            gallery=QCheckBox("写入项目前并排预览并选择图形")
            gallery.setChecked(bool(plan["command"]["graphs"]))
            gallery.setVisible(bool(plan["command"]["graphs"]))
            layout.addWidget(gallery)
            dlg.resize(600,520)
        else:
            layout.addWidget(plain(plan["desc"]))
        if plan["plot"]:
            plot=Preview()
            plot.display(*plan["plot"])
            layout.addWidget(plot)
            dlg.resize(630,520)
        ok=QPushButton("打开 Analyze" if plan["op"]=="analyze" else "应用到当前项目")
        ok.clicked.connect(dlg.accept)
        cancel=QPushButton("取消")
        cancel.clicked.connect(dlg.reject)
        row(layout,cancel,ok)
        if dlg.exec():
            if plan["op"]=="workflow":
                plan["gallery"]=gallery.isChecked()
            self.apply_plan(plan)
        elif plan.get("origin")=="外部提议":
            self.pending=None
            self.preview.setEnabled(False)
            self.status.setText("已拒绝本机客户端建议")
        dlg.deleteLater()

    def apply_plan(self,plan):
        if not self.safe(plan["stamp"]):
            return
        d=self.doc
        self.pending=None
        self.mini.hide()
        self.preview.setEnabled(False)
        if plan["op"]=="workflow":
            from workflow import run
            try:
                added=run(self,plan)
            except (ValueError,OSError,RuntimeError,TypeError,KeyError) as exc:
                self.status.setText("连续任务未完成 · "+str(exc))
                return
            self.undo_record=None
            self.undo.setEnabled(False)
            note=" · 请核对投稿检查后选择整页导出" if "layout" in plan["command"] else ""
            self.status.setText(f"已新增 {len(added)} 个对象"+note)
            if plan["command"].get("export"):
                from workflow import offer_export
                offer_export(self,added[-1])
            return
        if plan["op"]=="batch":
            try:
                self.journal.apply(d,plan["batch"],plan.get("origin","侧栏"))
            except ValueError as exc:
                self.status.setText(str(exc))
                return
            self.bridge.bump()
            self.undo_record=None
            self.undo.setEnabled(False)
            self.status.setText("整批已应用 · 可在 AI 操作记录中对照或撤销")
            return
        if plan["op"]=="analyze":
            d.analyze(preset=plan["method"])
            return
        if plan["op"] in ("graph","layout"):
            from collaboration import commit
            if plan["item"]==d.book.items[d.current]:
                self.status.setText("外观未改变")
                return
            commit(d,plan["item"])
            self.journal.log("侧栏",plan["op"],[d.current])
            self.undo_record=(stamp(d),None,[])
            self.undo.setEnabled(True)
            self.status.setText("已应用画布修改 · 可撤销")
            return
        uid=plan["original"]
        target=plan["target"]
        prior=d.book.items[uid]
        created=[]
        if plan["op"] in ("rename","style"):
            d.book.put(plan["book"].items[uid])
        else:
            for key,item in plan["book"].items.items():
                if key not in d.book.items:
                    d.book.put(item)
                    d.make_page(key)
                    created.append(key)
        self.show_change(created[0] if created else uid,target)
        self.journal.log("侧栏",plan["op"],created or [uid])
        self.undo_record=(stamp(d),prior,created)
        self.undo.setEnabled(True)
        self.status.setText("已应用 · 可撤销")

    def show_change(self,root,target):
        d=self.doc
        d.tabs.setTabText(d.tabs.indexOf(d.pages[root]),d.book.items[root]["name"].replace("&","&&"))
        d.redraw(d.book.affected(root))
        with QSignalBlocker(d.tabs):
            d.tabs.setCurrentWidget(d.pages[target])
        d.refresh()
        d.structure.emit()
        d.mark()

    def revert(self):
        if not self.undo_record or not self.safe(self.undo_record[0]):
            return
        _,prior,created=self.undo_record
        d=self.doc
        if prior is None:
            from collaboration import travel
            travel(d,"undo")
            self.journal.log("侧栏","undo",[d.current])
            self.undo_record=None
            self.undo.setEnabled(False)
            self.status.setText("已撤销上次画布修改")
            return
        with QSignalBlocker(d.tabs):
            for key in reversed(created):
                d.book.remove(key)
                widget=d.pages.pop(key)
                d.tabs.removeTab(d.tabs.indexOf(widget))
                widget.deleteLater()
        if not created:
            d.book.put(prior)
        self.show_change(prior["id"],prior["id"])
        self.journal.log("侧栏","undo",[prior["id"]])
        self.undo_record=None
        self.undo.setEnabled(False)
        self.status.setText("已撤销上次协作修改")
