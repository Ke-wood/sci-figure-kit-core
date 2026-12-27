"""Project-scoped, opt-in CLI chat and revision-bound edit previews."""
import json
from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QTextCursor, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QPlainTextEdit, QVBoxLayout, QWidget,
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
        self.session=[]
        self.client=None
        self.pending=None
        self.undo_record=None
        self.turn=None
        box=QVBoxLayout(self)
        doc.backend=QComboBox()
        doc.backend.addItems(backend)
        self.mode=QComboBox()
        self.mode.addItems(["问答","协作"])
        row(box,doc.backend,self.mode)
        doc.context=plain("")
        box.addWidget(doc.context)
        self.summary=QCheckBox("附结果摘要（可能含组名）")
        self.continue_chat=QCheckBox("附最近两轮")
        row(box,self.summary,self.continue_chat)
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("跟随当前对象。输入问题后发送。\\n协作模式支持预览图形修改。")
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
        doc.draft.setPlaceholderText("输入问题或修改要求…")
        doc.draft.setMaximumHeight(115)
        box.addWidget(doc.draft,1)
        self.inspect=QPushButton("发送内容")
        self.inspect.clicked.connect(self.inspect_prompt)
        self.submit=QPushButton("发送")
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

    def reset_chat(self):
        self.session.clear()
        self.log.clear()
        self.pending=None
        self.mini.hide()
        self.preview.setEnabled(False)
        self.status.setText("已清空本地对话")

    def reset_document(self):
        self.pending=None
        self.mini.hide()
        self.undo_record=None
        self.preview.setEnabled(False)
        self.undo.setEnabled(False)

    def prompt(self):
        provider=self.doc.backend.currentIndex()
        recent=[r[1:] for r in self.session if r[0]==provider][-2:] if self.continue_chat.isChecked() else []
        info=context(self.doc,self.summary.isChecked())
        mode=RULES if self.mode.currentIndex()==1 else "仅用中文直接回答，不输出操作。"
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
        dlg.exec()
        dlg.deleteLater()

    def busy(self,on):
        self.doc.ai_busy=on
        self.stop.setEnabled(on)
        for field in (self.doc.backend,self.mode,self.submit,self.clear,self.undo):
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
        self.turn=(stamp(doc),provider,question,self.mode.currentIndex(),doc.context.text())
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
        self.session.append((provider,question,answer.split(MARKER,1)[0]))
        self.session=self.session[-12:]
        if old!=stamp(self.doc):
            self.status.setText("回答属于 "+name+"，对象或数据已切换，建议不可应用")
            return
        self.status.setText("回答完成 · "+name)
        if edit:
            try:
                cmd=parse(answer)
                if cmd is not None:
                    self.pending=prepare(self.doc,cmd)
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
        if (token!=stamp(d) or d.running() or d.ai_busy or (d.live and d.live.conflict)):
            self.status.setText("对象或文件已变化，或有任务正在运行。请检查后重新提出请求。")
            return False
        return True

    def preview_change(self):
        plan=self.pending
        if not plan or not self.safe(plan["stamp"]):
            return
        dlg=QDialog(self)
        dlg.setWindowTitle("确认本地操作")
        layout=QVBoxLayout(dlg)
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
            self.apply_plan(plan)
        dlg.deleteLater()

    def apply_plan(self,plan):
        if not self.safe(plan["stamp"]):
            return
        d=self.doc
        self.pending=None
        self.mini.hide()
        self.preview.setEnabled(False)
        if plan["op"]=="analyze":
            d.analyze(preset=plan["method"])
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
        with QSignalBlocker(d.tabs):
            for key in reversed(created):
                d.book.remove(key)
                widget=d.pages.pop(key)
                d.tabs.removeTab(d.tabs.indexOf(widget))
                widget.deleteLater()
        if not created:
            d.book.put(prior)
        self.show_change(prior["id"],prior["id"])
        self.undo_record=None
        self.undo.setEnabled(False)
        self.status.setText("已撤销上次协作修改")
