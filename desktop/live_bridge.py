"""Per-project live collaboration. Explicit session grant, local IPC, no filesystem commands."""
import hashlib
import json
import secrets
from PySide6.QtCore import QTimer,Qt
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QApplication,QWidget,QComboBox,QPushButton,QLabel,QHBoxLayout,QVBoxLayout,QCheckBox

from actions import stamp,context
from collaboration import candidate,commit,info,travel
from extensions import require,discover
from methods import METHODS
from sheet_formats import layout

LIMIT = 256*1024


class Controls(QWidget):
    def __init__(self,chat):
        super().__init__(chat)
        self.chat = chat
        self.doc = chat.doc
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.connect_client)
        self.clients = set()
        self.key = None
        self.generation = 0
        self.mode = QComboBox()
        self.mode.addItems(["本机 · 只读","本机 · 可编辑"])
        self.mode.setToolTip("只读共享当前对象、选区范围和图层信息。可编辑还允许运行已登记分析、修改画布和撤销重做。切换项目后自动断开。")
        self.start = QPushButton("开启连接")
        self.start.clicked.connect(self.toggle)
        self.copy = QPushButton("复制连接码")
        self.copy.setEnabled(False)
        self.copy.clicked.connect(self.copy_code)
        self.cross = QCheckBox("跨对象协作 · 共享本项目图形与排版清单")
        self.results = QCheckBox("允许读取结果摘要")
        self.results.setToolTip("可能包含样本标识和组名。原始数据表不对外提供。")
        self.canvas = QCheckBox("允许读取当前图形或 Layout 画面")
        self.canvas.setToolTip("仅限画布区域，可能包含标签、数据点和标注。")
        self.note = QLabel("外部 AI 未连接 · 仅本机")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        row = QHBoxLayout()
        for w in (self.mode,self.start):
            row.addWidget(w)
        box.addLayout(row)
        another = QHBoxLayout()
        another.addWidget(self.results)
        another.addWidget(self.copy)
        box.addLayout(another)
        box.addWidget(self.canvas)
        box.addWidget(self.cross)
        box.addWidget(self.note)
        self.doc.tabs.currentChanged.connect(self.bump)

    def bump(self,*args):
        self.generation += 1
        if self.chat.pending and self.chat.pending.get("origin")=="外部提议":
            self.chat.pending = None
            self.chat.preview.setEnabled(False)

    def toggle(self):
        if self.key:
            self.stop()
            return
        code = secrets.token_hex(16)
        if not self.server.listen("sfk-"+code):
            self.note.setText(self.server.errorString())
            return
        self.key = code
        self.chat.connection_label()
        self.bound = self.doc.book
        self.write = bool(self.mode.currentIndex())
        self.share = self.results.isChecked()
        self.multi = self.cross.isChecked()
        self.cross.setEnabled(False)
        self.visual = self.canvas.isChecked()
        self.canvas.setEnabled(False)
        self.mode.setEnabled(False)
        self.results.setEnabled(False)
        self.start.setText("断开")
        self.copy.setEnabled(True)
        self.note.setText("已开启 · "+self.mode.currentText()+" · 仅向可信本机客户端提供连接码")

    def copy_code(self):
        if self.key:
            QApplication.clipboard().setText(self.key)
            self.note.setText("连接码已复制 · 切换项目或断开后失效")

    def stop(self):
        self.bump()
        if not self.key:
            return
        self.key = self.bound = None
        if hasattr(self.chat,"bridge"):
            self.chat.connection_label()
        self.server.close()
        for client in list(self.clients):
            client.abort()
        self.mode.setEnabled(True)
        self.results.setEnabled(True)
        self.canvas.setEnabled(True)
        self.cross.setEnabled(True)
        self.start.setText("开启连接")
        self.copy.setEnabled(False)
        self.note.setText("已断开 · 旧连接码已失效")

    def connect_client(self):
        while self.server.hasPendingConnections():
            c = self.server.nextPendingConnection()
            if not self.key or len(self.clients)>=8:
                c.abort()
                c.deleteLater()
                continue
            self.clients.add(c)
            c.setReadBufferSize(LIMIT+1)
            c.disconnected.connect(lambda s=c:self.drop(s))
            c.readyRead.connect(lambda s=c:self.read(s))
            timer = QTimer(c)
            timer.setSingleShot(True)
            timer.timeout.connect(c.abort)
            timer.start(10000)
            if c.bytesAvailable():
                self.read(c)

    def drop(self,c):
        self.clients.discard(c)
        c.deleteLater()

    def read(self,c):
        if c not in self.clients or getattr(c,"answered",False):
            return
        if c.bytesAvailable()>LIMIT:
            c.abort()
            return
        if not c.canReadLine():
            return
        c.answered = True
        try:
            req = json.loads(bytes(c.readLine()).decode("utf8"))
            reply = self.request(req)
            raw = json.dumps(reply,ensure_ascii=False,allow_nan=False).encode()
            require(len(raw)<=2**20,"上下文过大，请关闭结果摘要")
        except Exception as exc:
            raw = json.dumps(dict(error=str(exc)[:360] or "无效实时请求")).encode()
        if c in self.clients:
            c.write(raw+b"\n")
            c.disconnectFromServer()

    def token(self):
        d = self.doc
        reports = [(k,getattr(p,"snapshot",None) and p.snapshot.get("sha256"))
                   for k,p in d.pages.items() if d.book.items[k]["kind"]=="analysis"]
        body = [self.key,stamp(d),reports,d.running(),d.ai_busy]
        return hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()

    def state(self):
        d = self.doc
        obj = d.book.items[d.current]
        data = context(d,self.share)
        data.update(info(d,True))
        chain = d.book.lineage(d.current)
        data["lineage"] = [dict(kind=d.book.items[k]["kind"],name=d.book.items[k]["name"],id=k) for k in chain]
        if len(chain)>1 and "plan" in d.book.items[chain[1]]:
            data["result_ready"] = bool(d.pages[chain[1]].snapshot)
        if obj["kind"]=="table":
            data["extensions"] = [k for k,e in discover()["entries"].items() if e["kind"]=="analysis"
                                  and layout(obj) in METHODS[e["method"]][1]]
        if obj["kind"]=="graph":
            data["render"] = getattr(d.pages[d.current],"graph_message","") or "ready"
        if self.multi:
            from batch_edit import canvases
            if obj["kind"]=="layout":
                job = d.pages[d.current].job
                data["proof_ready"] = bool(job.images) and len(job.images)==len(obj["panels"]) and not job.proc
                if self.share and data["proof_ready"]:
                    data["checks"] = job.checks()
            data["canvases"] = canvases(d)
            data["batch_history"] = dict(undo=len(self.chat.journal.done),redo=len(self.chat.journal.future))
        return dict(protocol="sfk/live/1",revision=self.token(),target=d.current,name=obj["name"],
                    writable=self.write,canvas=self.visual,summary=self.share,busy=d.running() or d.ai_busy,context=data)

    def request(self,req):
        d = self.doc
        require(self.key and self.bound is d.book and getattr(self.window(),"active",None) is d,
                "连接已失效，请重新连接当前项目")
        require(isinstance(req,dict),"实时请求需要 JSON 对象")
        op = req.get("action")
        if op=="state" and set(req)=={"action"}:
            return self.state()
        if op=="history" and self.multi and set(req)=={"action"}:
            return dict(events=self.chat.journal.events)
        if op=="canvas":
            from PySide6.QtCore import QBuffer,QIODevice
            require(self.visual and set(req)=={"action","revision"} and req["revision"]==self.token(),
                    "画面读取未授权或对象已变化")
            obj = d.book.items[d.current]
            require(obj["kind"] in ("graph","layout"),"仅可查看图形或 Layout")
            page = d.pages[d.current]
            require(not QApplication.activeModalWidget() and not d.running(),"请等待画布就绪")
            if obj["kind"]=="graph":
                panel = d.graph_panel
                require(d.current not in panel.waiting and not (panel.job and panel.job[0]==d.current)
                        and not page.problem,"图形尚未就绪")
            else:
                require(bool(page.job.images) and len(page.job.images)==len(obj["panels"]),"版面尚未就绪")
            from direct_edit import capture_canvas
            pix = capture_canvas(page)
            buf = QBuffer()
            require(buf.open(QIODevice.OpenModeFlag.WriteOnly))
            for width in (1280,880,600):
                img = pix.scaled(min(width,pix.width()),min(width,pix.height()),Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
                buf.seek(0)
                buf.buffer().clear()
                require(img.save(buf,"PNG"),"无法读取画布")
                if buf.size()<700000:
                    break
            return dict(revision=req["revision"],mime="image/png",png=bytes(buf.data().toBase64()).decode("ascii"))
        if op=="elements":
            from svg_model import svg_elements
            require(set(req)<={"action","revision","layer","offset"} and req.get("revision")==self.token(),
                    "请先刷新 state")
            obj = d.book.items[d.current]
            layers = obj.get("appearance",{}).get("fine",{}).get("hybrid",[])
            index,offset = req.get("layer",0),req.get("offset",0)
            require(type(index) is int and 0<=index<len(layers) and layers[index]["kind"]=="svg"
                    and type(offset) is int and offset>=0,"请选择 SVG 图层及有效起点")
            elements = svg_elements(layers[index])
            return dict(revision=req["revision"],count=len(elements),elements=elements[offset:offset+50])
        require(op in ("preview","review","apply") and set(req)=={"action","revision","command"},"未知请求")
        require(self.write or op in ("preview","review"),"当前连接只读")
        require(not QApplication.activeModalWidget() and not d.running() and not d.ai_busy,"工作台忙或正在编辑对话框")
        if d.live:
            d.live.check()
            require(not d.live.conflict,"磁盘版本冲突")
        require(self.bound is d.book and self.token()==req["revision"],"对象、选区或数据已变化，请重新读取 state")
        cmd = req["command"]
        require(isinstance(cmd,dict),"无效操作")
        kind = cmd.get("op")
        if op=="review":
            from actions import prepare
            require(kind in ("batch","workflow") and self.multi,"请开启跨对象协作后提交建议")
            require(not self.chat.pending,"已有待确认的修改，请先处理")
            proposal = prepare(d,cmd)
            proposal["origin"] = "外部提议"
            self.chat.pending = proposal
            self.chat.connection.setChecked(False)
            self.chat.preview.setEnabled(True)
            label = "连续任务" if kind=="workflow" else proposal["desc"]
            self.chat.status.setText("本机客户端建议 · "+label+" · 请预览后确认")
            self.window().statusBar().showMessage(self.chat.status.text(),8000)
            return dict(action=op,applied=False,queued=True,revision=self.token())
        summary = {}
        if kind=="workflow":
            from workflow import preview
            require(self.multi and op=="preview","连续任务需开启跨对象协作并通过 review 人工确认")
            summary = preview(d,cmd)["details"]
        elif kind in ("batch","undo_batch","redo_batch"):
            from batch_edit import stage
            require(self.multi,"请先开启跨对象协作")
            journal = self.chat.journal
            if kind=="batch":
                plan = stage(d,cmd)
            else:
                require(set(cmd)=={"op"})
                plan = journal.check(d,kind=="redo_batch")
            summary = dict(count=plan["count"],diff=plan["diff"])
            if kind=="undo_batch":
                from batch_edit import describe
                summary["diff"] = describe(plan["after"],plan["before"],d.book.items)
            if op=="apply":
                if kind=="batch":
                    journal.apply(d,plan,"本机")
                else:
                    journal.travel(d,"本机",kind=="redo_batch")
        elif kind in ("undo","redo"):
            require(set(cmd)=={"op"} and info(d).get(kind),"没有可用的图形历史")
            if op=="apply":
                travel(d,kind)
        elif kind=="new_graph":
            from linked import validate_links
            from uuid import uuid4
            require(set(cmd)=={"op","name"} and isinstance(cmd["name"],str))
            obj = d.book.items[d.current]
            require(obj["kind"] in ("analysis","graph"),"请先选择分析结果或图形")
            source = obj["source"] if obj["kind"]=="graph" else d.current
            if "plan" in d.book.items[source]:
                require(bool(d.pages[source].snapshot),"分析快照尚未就绪")
            new = dict(obj) if obj["kind"]=="graph" else dict(kind="graph",source=source,style="dot",points=True)
            new.update(id=str(uuid4()),name=cmd["name"].strip())
            validate_links(dict(objects=[*d.book.items.values(),new],draft=""))
            summary = dict(source=source,name=new["name"])
            if op=="apply":
                from copy import deepcopy
                uid = d.book.put(deepcopy(new))
                d.make_page(uid)
                d.update_branch(uid)
                d.tabs.setCurrentWidget(d.pages[uid])
                d.structure.emit()
        elif kind=="analyze":
            from extensions import analyze_plan
            from methods import prepare_input
            from linked import summarize
            from sheet_formats import descriptive
            require(set(cmd)=={"op","extension","unit","graph"} and type(cmd["graph"]) is bool)
            table = d.book.items[d.current]
            require(table["kind"]=="table","请选择来源表")
            entries = discover()["entries"]
            plan,_ = analyze_plan(entries,cmd["extension"],cmd["unit"])
            require(layout(table) in METHODS[plan["method"]][1],"表型不兼容")
            if plan["method"]=="describe":
                summarize(descriptive(table),plan["interval"])
            else:
                prepare_input(table,plan,items=d.book.items)
            summary = dict(plan=plan,create_graph=cmd["graph"])
            if op=="apply":
                from extension_dialog import create_analysis
                create_analysis(d,table,entries,cmd["extension"],cmd["unit"],cmd["graph"])
        else:
            item = candidate(d,cmd)
            require(item!=d.book.items[d.current],"没有变化")
            if item["kind"]=="graph":
                from collaboration import graph_info
                summary = graph_info(item,d.book.items[item["source"]].get("plan",{}),True)
            else:
                summary = dict(panels=item["panels"])
            if op=="apply":
                commit(d,item)
        if op=="apply":
            if kind not in ("batch","undo_batch","redo_batch"):
                self.chat.journal.log("本机",kind,[d.current])
            self.bump()
            self.note.setText("本机 AI 已执行 "+kind+" · "+d.book.items[d.current]["name"])
            self.window().statusBar().showMessage(self.note.text(),6000)
        return dict(action=op,operation=kind,applied=op=="apply",target=d.current,revision=self.token(),
                    preview=summary if op=="preview" else None)
