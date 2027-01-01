"""A real-data gallery. Work on a private copy and commit only the chosen graph."""
import json
from pathlib import Path
import sys


def previews(root):
    from graph_worker import render
    from shutil import copyfile
    for index,card in enumerate(json.loads((root/"cards.json").read_text("utf8"))):
        try:
            if "data" in card:
                (root/"description.json").write_text(json.dumps(card["data"]),"utf8")
            render(root,card["style"],preview=lambda:False)
            copyfile(root/"preview.png",root/f"card-{index}.png")
            result = dict(index=index,hints=json.loads((root/"proof.json").read_text("utf8")))
        except Exception as exc:
            result = dict(index=index,error=str(exc)[:230])
        print(json.dumps(result),flush=True)


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    previews(Path.cwd())
else:
    import shutil
    from tempfile import TemporaryDirectory
    from PySide6.QtCore import Qt,QProcess,QTimer,QSize
    from PySide6.QtGui import QPixmap,QIcon
    from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QHBoxLayout,QGridLayout,QPushButton,
                                   QToolButton,QWidget,QScrollArea,QMessageBox,QButtonGroup,QLineEdit,QComboBox)
    from analyze import python_path
    from result_preview import Results,descriptive_tables
    from PySide6.QtWidgets import QSplitter
    from chart_choices import choices,variant
    from linked import summarize
    from sheet_formats import descriptive


    class Picker(QDialog):
        def __init__(self,parent,root,title,items,replace,tables=None,caption=""):
            super().__init__(parent)
            self.root = root
            self.items = items
            self.layered = any(key in items for key in ("raincloud","custom"))
            self.index = None
            self.replace = False
            self.setWindowTitle("Graph · 选择图型")
            box = QVBoxLayout(self)
            heading = QLabel(title)
            heading.setTextFormat(Qt.TextFormat.PlainText)
            heading.setWordWrap(True)
            heading.setStyleSheet("font-size:16px;font-weight:600;padding:6px")
            box.addWidget(heading)
            filters = QHBoxLayout()
            self.origin = QComboBox()
            for label,key in [("全部来源",""),("内置与当前图","builtin"),("个人图型","personal"),("Mod","mod")]:
                self.origin.addItem(label,key)
            filters.addWidget(self.origin)
            self.search = QLineEdit()
            self.search.setClearButtonEnabled(True)
            self.search.setPlaceholderText("查找图型 · 输入名称或英文关键词")
            filters.addWidget(self.search,1)
            self.count = QLabel()
            filters.addWidget(self.count)
            self.enlarge = QPushButton("放大查看")
            self.enlarge.setEnabled(False)
            self.enlarge.clicked.connect(self.review)
            filters.addWidget(self.enlarge)
            box.addLayout(filters)
            self.status = QLabel("正在用当前数据绘制候选图…")
            self.status.setTextFormat(Qt.TextFormat.PlainText)
            self.status.setWordWrap(True)
            box.addWidget(self.status)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            holder = QWidget()
            grid = QGridLayout(holder)
            self.grid = grid
            grid.setAlignment(Qt.AlignmentFlag.AlignTop)
            self.group = QButtonGroup(self)
            self.cards = []
            self.hints = {}
            screen = self.screen().availableGeometry()
            cols = min(len(items),2 if screen.width()>=970 else 1)
            width = min(300,max(190,(screen.width()-510)//cols))
            for i,(key,label) in enumerate(items.items()):
                b = QToolButton()
                b.setFixedSize(width,int(width*.75))
                b.setIconSize(QSize(width-18,int(width*.75)-42))
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                b.setToolTip(label+" · "+key)
                b.setText(label.replace("&","&&"))
                b.setCheckable(True)
                b.setEnabled(False)
                b.setStyleSheet("QToolButton{background:#fff;color:#233847;border:1px solid #cbd6dc;border-radius:7px}"
                                "QToolButton:hover{border:2px solid #56a39e}QToolButton:checked{border:3px solid #137e78}"
                                "QToolButton:disabled{color:#7e8c94;background:#f4f7f8}")
                self.group.addButton(b,i)
                self.cards.append(b)
                grid.addWidget(b,i//cols,i%cols)
            self.cols = cols
            self.group.idClicked.connect(self.choose)
            self.search.textChanged.connect(self.filter_cards)
            self.origin.currentIndexChanged.connect(lambda:self.filter_cards(self.search.text()))
            scroll.setWidget(holder)
            self.scroll = scroll
            self.results = Results(tables or {},caption)
            self.split = QSplitter(Qt.Orientation.Horizontal)
            self.split.setChildrenCollapsible(False)
            self.split.addWidget(self.results)
            self.split.addWidget(scroll)
            self.split.setSizes([430,width*cols+48])
            box.addWidget(self.split,1)
            row = QHBoxLayout()
            box.addLayout(row)
            cancel = QPushButton("取消")
            cancel.clicked.connect(self.reject)
            row.addWidget(cancel)
            if self.layered:
                note = QLabel("选定后，可在「分组图层」逐组添加点、柱、箱线和密度。")
                note.setWordWrap(True)
                row.addWidget(note)
            row.addStretch()
            self.apply = QPushButton("替换当前图")
            self.apply.setVisible(replace)
            self.apply.setEnabled(False)
            self.apply.clicked.connect(lambda:self.finish(True))
            row.addWidget(self.apply)
            self.create = QPushButton("＋ 新建关联图")
            self.create.setEnabled(False)
            self.create.clicked.connect(lambda:self.finish(False))
            row.addWidget(self.create)
            self.filter_cards("")
            self.resize(min(screen.width()-60,width*cols+510),min(screen.height()-85,780))
            self.proc = QProcess(self)
            self.proc.setWorkingDirectory(str(root))
            self.proc.readyReadStandardOutput.connect(self.receive)
            self.proc.finished.connect(self.complete)
            self.proc.errorOccurred.connect(lambda *_:self.status.setText("预览进程不可用，请检查绘图环境"))
            self.proc.start(str(python_path()),["-I","-X","utf8","-u",str(Path(__file__).resolve())])
            QTimer.singleShot(120000,self,self.timeout)

        def filter_cards(self,text):
            words = text.casefold().split()
            visible = []
            for i,(key,b) in enumerate(zip(self.items,self.cards)):
                self.grid.removeWidget(b)
                match = all(w in (key+" "+b.text()).casefold() for w in words)
                source = key.split("/",1)[0] if "/" in key else "builtin"
                match = match and self.origin.currentData() in ("",source)
                b.setVisible(match)
                if match:
                    self.grid.addWidget(b,len(visible)//self.cols,len(visible)%self.cols)
                    visible.append(i)
            self.grid.activate()
            self.scroll.verticalScrollBar().setValue(0)
            self.count.setText(f"{len(visible)} / {len(self.cards)}")
            if self.index not in visible:
                if self.index is not None:
                    self.group.setExclusive(False)
                    self.cards[self.index].setChecked(False)
                    self.group.setExclusive(True)
                self.index = None
                self.results.select("",None,[])
                for button in (self.create,self.apply,self.enlarge):
                    button.setEnabled(False)
                for i in visible:
                    if self.cards[i].isEnabled():
                        self.cards[i].click()
                        break

        def review(self):
            if self.index is None:
                return
            i = self.index
            dialog = QDialog(self)
            dialog.setWindowTitle(self.cards[i].text())
            box = QVBoxLayout(dialog)
            scroll = QScrollArea()
            scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
            view = QLabel()
            pix = QPixmap(str(self.root/f"card-{i}.png"))
            view.setPixmap(pix)
            view.resize(pix.size())
            scroll.setWidget(view)
            box.addWidget(scroll,1)
            note = QLabel()
            note.setTextFormat(Qt.TextFormat.PlainText)
            note.setWordWrap(True)
            note.setText("\n".join(self.hints[i]) or "请复核误差表达、配色与标注。")
            box.addWidget(note)
            dialog.resize(min(1050,self.screen().availableGeometry().width()-60),
                          min(670,self.screen().availableGeometry().height()-95))
            dialog.exec()
            dialog.deleteLater()

        def timeout(self):
            if self.proc.state()!=QProcess.ProcessState.NotRunning:
                self.proc.kill()

        def receive(self):
            while self.proc.canReadLine():
                line = bytes(self.proc.readLine())
                try:
                    state = json.loads(line)
                    i = state["index"]
                except (ValueError,KeyError,TypeError):
                    continue
                b = self.cards[i]
                if "error" in state:
                    b.setToolTip(state["error"])
                    self.status.setText(state["error"])
                    continue
                pix = QPixmap(str(self.root/f"card-{i}.png"))
                if not pix.isNull():
                    self.hints[i] = state.get("hints",[])
                    b.setIcon(QIcon(pix))
                    b.setEnabled(True)
                    if self.index is None and not b.isHidden():
                        b.click()

        def complete(self,code,*_):
            self.receive()
            if code:
                self.status.setText("候选图绘制未完成，请检查绘图环境")
            elif all(b.isEnabled() for b in self.cards):
                self.status.setText("选择图型后新建或替换。各图保留独立样式，数据来源保持关联。")

        def choose(self,index):
            self.index = index
            pix = QPixmap(str(self.root/f"card-{index}.png"))
            self.results.select(self.cards[index].text().replace("&&","&"),pix,self.hints.get(index,[]))
            self.enlarge.setEnabled(True)
            self.apply.setEnabled(True)
            self.create.setEnabled(True)

        def finish(self,replace):
            self.replace = replace
            self.accept()

        def done(self,code):
            if self.proc.state()!=QProcess.ProcessState.NotRunning:
                self.proc.kill()
                self.proc.waitForFinished(2000)
            super().done(code)


    def open_picker(doc):
        with TemporaryDirectory() as folder:
            try:
                select(doc,Path(folder))
            except (OSError,ValueError,KeyError) as exc:
                QMessageBox.warning(doc.tabs,"图型选择器",str(exc))


    def select(doc,root):
        book = doc.book
        uid = doc.current
        chain = book.lineage(uid)
        table = book.items[chain[0]]
        source = chain[1] if len(chain)>1 else None
        analysis = book.items.get(source,{})
        obj = book.items[uid] if book.items[uid]["kind"]=="graph" else None
        plan = analysis.get("plan",{})
        report = doc.pages.get(source)
        version = book.versions.get(source or uid)
        snapshot = None
        if plan:
            if not report.snapshot or report.job:
                raise ValueError("请先完成来源分析")
            snapshot = report.snapshot["sha256"]
            for name in ("request.json","data.csv","settings.json","analysis.json","comparisons.csv","estimates.csv"):
                shutil.copyfile(Path(report.tmp.name)/name,root/name)
        else:
            error = analysis.get("error","SD")
            groups = summarize(descriptive(table),error)
            if not 1<=len(groups)<=12:
                raise ValueError("原始数据预览支持 1–12 组")
        items = choices(plan,table,report.tables if plan else {})
        combinations = {"raw":("dot",["points"]),"bars_only":("bar",["bar"]),
                        "bar_box":("box",["bar","box"]),"box_only":("box",["box"])}
        if not plan:
            items.update(split_right="左半琴 · 右空心点",split_left="左空心点 · 右半琴")
            items.update(raw="仅散点",bars_only="仅柱",bar_box="柱＋箱线",box_only="仅箱线")
        custom = (obj or {}).get("appearance",{}).get("fine",{}).get("layers")
        composition = (obj or {}).get("appearance",{}).get("fine",{}).get("composition")
        native = (obj or {}).get("appearance",{}).get("fine",{}).get("native")
        if custom or composition or native:
            items = {"custom":"当前组合 · 自定义图层",**items}
        cards = []
        for choice in items:
            key = combinations[choice][0] if not plan and choice in combinations else choice
            if choice in ("split_right","split_left"):
                key = "raincloud"
            if choice=="custom":
                key = obj["appearance"]["view"] if plan else obj["style"]
            card = dict(style=variant(obj,plan,key))
            if choice=="custom":
                if native:
                    card["style"]["fine"]["native"] = native
                if custom:
                    card["style"]["fine"]["layers"] = custom
                if composition:
                    card["style"]["fine"]["composition"] = composition
            if not plan:
                points = obj["points"] if choice=="custom" else True
                if choice in ("split_right","split_left"):
                    from composition import default_group,split
                    card["style"]["fine"]["composition"] = dict(groups={
                        name:split(default_group(name),choice=="split_right") for name,*_ in groups})
                if choice in combinations:
                    active = combinations[choice][1]
                    points = "points" in active
                    card["style"]["fine"]["layers"] = {
                        name:active+["no_center","no_error"] for name,*_ in groups}
                card["data"] = dict(groups=groups,error=error,chart=key,points=points)
            cards.append(card)
        from shape_choices import candidates
        issues = []
        for key,label,card in candidates(doc.styles.library.directory,obj,plan,table,root,
                                         None if plan else groups,None if plan else error):
            if key is None:
                issues.append(label)
                continue
            items[key] = label
            cards.append(card)
        (root/"cards.json").write_text(json.dumps(cards,allow_nan=False),"utf8")
        title = table["name"]+"   /   "+(analysis.get("name") or "描述统计 · Mean ± SD")
        if plan:
            from methods import METHODS
            caption = METHODS[plan["method"]][0]+" · "+plan["interval"]
            tables = dict(report.tables)
        else:
            caption = "Median [Q1, Q3]" if error=="IQR" else "Mean ± "+error
            tables = descriptive_tables(groups,error)
        dlg = Picker(doc.tabs,root,title,items,bool(obj),tables,caption)
        if issues:
            dlg.origin.setItemText(0,"全部来源 · "+str(len(issues))+" 项不适用")
            dlg.origin.setToolTip("\n".join(issues))
        try:
            if not dlg.exec() or dlg.index is None:
                return
            chosen = cards[dlg.index]
            if chosen.get("mapping"):
                message = "组数不同，仅应用以下映射，其余组保留原样。自定义映射可在个人图型库完成。\n"+"，".join(chosen["mapping"])
                if QMessageBox.question(doc.tabs,"确认部分映射",message)!=QMessageBox.StandardButton.Yes:
                    return
            if (doc.current!=uid or (obj and obj!=book.items.get(uid)) or doc.book is not book or version!=book.versions.get(source or uid)
                    or (plan and (report.job or not report.snapshot or report.snapshot["sha256"]!=snapshot))):
                raise ValueError("来源数据已变化，请重新打开图型选择器")
            key = list(items)[dlg.index]
            fields = dict(appearance=chosen["style"])
            if "extensions" in chosen:
                fields["extensions"] = chosen["extensions"]
            if not plan:
                payload = cards[dlg.index]["data"]
                fields.update(style=payload["chart"],points=payload["points"])
            if obj and dlg.replace:
                doc.graph_panel.apply_change(dict(obj,**fields),refresh=True)
                if dlg.layered:
                    doc.graph_panel.layers.expand()
                return
            if not source:
                from contrast_manager import unique
                name = unique({v["name"].casefold() for v in book.items.values()},table["name"][:50]+" · Summary")
                source = book.create("analysis",name,uid,"SD")
                doc.make_page(source)
                doc.redraw([source])
            graph = doc.linked_graph(source,True)
            book.change(graph,**fields)
            doc.update_branch(graph)
            doc.tabs.setCurrentWidget(doc.pages[graph])
            doc.structure.emit()
            if dlg.layered:
                doc.graph_panel.layers.expand()
                doc.side.widget(0).ensureWidgetVisible(doc.graph_panel.layers.header)
        finally:
            dlg.deleteLater()
