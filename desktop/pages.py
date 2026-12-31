"""Linked project views. One widget per object and one calculation per analysis."""
from PySide6.QtCore import Qt, Signal, QSignalBlocker
from grid import Grid, NewSheet
from sheet_formats import headers,layout, FORMATS,EXPRESSION_FORMATS
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QHeaderView, QInputDialog, QLabel, QMenu, QMessageBox,
    QVBoxLayout, QPushButton, QTabWidget, QTableWidget, QTableWidgetItem, QWidget,
)

from linked import Book, ERRORS, PARENT, STYLES
from preview import Preview
from analyze import Analyze, Report
from methods import upstream_ids,binding,EXPRESSION,prepare_input, COMPARE, ADJUST
from relations import relatives
from followup import Followup
from graph_panel import GraphPanel
from layout_view import LayoutPage,LayoutTools
from navigation import ObjectTabs
from inspector import organize,show_sections

TITLES = {"table": "Data", "analysis": "Summary", "graph": "Graph","adjustment":"Adjusted","layout":"Layout"}


def text(layout, caption):
    label = QLabel(caption)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)
    layout.addWidget(label)
    return label


class ResultTable(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.title = text(layout, "")
        self.title.setObjectName("heading")
        self.grid = QTableWidget()
        self.grid.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.grid.setAlternatingRowColors(True)
        layout.addWidget(self.grid)
        self.info = text(layout, "")
        self.copy_button = QPushButton("复制结果表（含列名）")
        self.copy_button.clicked.connect(self.copy_all)
        layout.addWidget(self.copy_button)

    def display(self, path, result, error):
        groups, issue = result
        self.title.setText(path)
        self.grid.clear()
        self.grid.setRowCount(len(groups))
        self.copy_button.setEnabled(not issue)
        self.grid.setVisible(not issue)
        self.info.setText("无法计算 · "+issue if issue else
                          "Q1 / Q3 为第 25 / 75 百分位数，按包含端点的线性插值计算。" if error == "IQR"
                          else "按独立观测计算样本标准差。" if error == "SD"
                          else "按独立观测计算 SEM = SD / √n。")
        headings = ["Group","n"] + (["Median","Q1","Q3"] if error == "IQR" else ["Mean",error])
        self.grid.setColumnCount(len(headings))
        self.grid.setHorizontalHeaderLabels(headings)
        self.rows = [headings]
        for i,(name, values, m, spread) in enumerate(groups):
            bounds = spread if error == "IQR" else (spread,)
            row = [name, str(len(values)), *[str(x) for x in (m,*bounds)]]
            self.rows.append(row)
            for j, value in enumerate(row):
                item = QTableWidgetItem(value if j < 2 else f"{float(value):.7g}")
                item.setToolTip(value)
                self.grid.setItem(i,j,item)

    def toPlainText(self):
        body = "\n".join("\t".join(row) for row in self.rows)
        return "\n".join((self.title.text(),body,self.info.text()))

    def copy_all(self):
        if self.copy_button.isEnabled():
            rows = [self.rows[0]]
            for name, *values in self.rows[1:]:
                name = name.replace("\t"," ").replace("\n"," ").replace("\r"," ")
                if name.startswith(("=","+","-","@")):
                    name = "'" + name
                rows.append([name,*values])
            QApplication.clipboard().setText("\n".join("\t".join(row) for row in rows))


class Pages(QWidget):
    structure = Signal()

    def setup_pages(self, layout):
        from auto_analysis import Automatic
        self.automatic = Automatic(self)
        self.tabs = ObjectTabs(self)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.currentChanged.connect(self.refresh)
        self.tabs.tabBarDoubleClicked.connect(self.rename_tab)
        self.pages = {}
        self.default_error = "SD"
        self.actions = QMenu(self)
        for caption, op in [("新建数据表…","sheet"), ("Analyze…","analyze"),
                            ("新建图形…","graph"), ("新建 Layout…","layout"), ("复制当前对象","copy"),
                            ("连同下游一起复制","branch"), ("重命名","rename"),
                            ("更改来源…","link"), ("移除当前对象…","remove")]:
            self.actions.addAction(caption, lambda checked=False, key=op: self.manage(key))
        self.sheet_hint = text(layout,"")
        self.preview_button = QPushButton("粘贴预览   Ctrl+Shift+V")
        self.preview_button.clicked.connect(lambda:self.table.safe(self.table.preview_paste))
        layout.addWidget(self.preview_button)
        self.sample_button = QPushButton("＋ 从列名生成 SampleInfo")
        self.sample_button.clicked.connect(self.make_sample_sheet)
        layout.addWidget(self.sample_button)
        self.selection_info = text(layout,"")
        self.path_label = text(layout, "")
        self.related = QComboBox()
        self.related.setMinimumContentsLength(10)
        self.related.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.related.activated.connect(self.follow)
        layout.addWidget(self.related)
        self.new_child = QPushButton()
        self.new_child.clicked.connect(self.next_object)
        layout.addWidget(self.new_child)
        from contrast_manager import extract
        self.extract_button = QPushButton("提取交集为独立表达表")
        self.extract_button.clicked.connect(lambda:extract(self))
        layout.addWidget(self.extract_button)
        self.manager_button = QPushButton("Contrast · 批量与联合比较…")
        self.manager_button.clicked.connect(lambda:self.manage_contrasts())
        layout.addWidget(self.manager_button)
        from chart_picker import open_picker
        self.picker = QPushButton("Graph · 结果与候选图并排预览…")
        self.picker.clicked.connect(lambda:open_picker(self))
        layout.addWidget(self.picker)
        self.variant = QPushButton("＋ 同一结果新建图形")
        self.variant.clicked.connect(self.new_variant)
        layout.addWidget(self.variant)
        self.graph_panel = GraphPanel(self)
        layout.addWidget(self.graph_panel)
        self.rerun = QPushButton("修改参数 / 重新运行")
        self.rerun.clicked.connect(lambda: self.analyze(self.analysis))
        layout.addWidget(self.rerun)
        self.export_graph = QPushButton("导出图形和统计结果…")
        self.export_graph.clicked.connect(self.export_current_graph)
        layout.addWidget(self.export_graph)
        self.save_figure = QPushButton("仅导出图形 · PDF / SVG / PNG")
        self.save_figure.clicked.connect(self.save_current_figure)
        layout.addWidget(self.save_figure)
        self.qc_button = QPushButton("＋ 差异热图 / Sample QC")
        self.qc_button.clicked.connect(lambda:self.pathway(qc=True))
        layout.addWidget(self.qc_button)
        self.pathway_button = QPushButton("＋ GO / KEGG / GSEA")
        self.pathway_button.clicked.connect(lambda:self.pathway())
        layout.addWidget(self.pathway_button)
        self.adjust_button = QPushButton("＋ 下游多重校正与区间图")
        self.adjust_button.clicked.connect(lambda:self.manage("adjustment"))
        layout.addWidget(self.adjust_button)
        self.correct = QComboBox()
        self.correct.addItems(ADJUST)
        self.correct.currentTextChanged.connect(self.set_correction)
        layout.addWidget(self.correct)
        self.method_label = text(layout, "")
        self.error = QComboBox()
        self.error.addItems(ERRORS)
        self.error.currentTextChanged.connect(self.method)
        layout.addWidget(self.error)
        self.method_note = text(layout,"")
        self.style_label = text(layout, "当前图形")
        self.chart = QComboBox()
        self.chart.addItems(["点区间图", "柱状图", "箱线图", "小提琴图", "雨云图"])
        self.chart.currentIndexChanged.connect(self.appearance)
        layout.addWidget(self.chart)
        self.points = QCheckBox("显示原始观测")
        self.points.toggled.connect(self.appearance)
        layout.addWidget(self.points)
        self.layout_tools = LayoutTools(self)
        layout.addWidget(self.layout_tools)
        organize(self,layout)
        layout.addStretch()

    def data(self):
        data = self.book.export(self.draft.toPlainText())
        for obj in data["objects"]:
            report = self.pages[obj["id"]]
            if isinstance(report,Report) and report.snapshot:
                obj["snapshot"] = report.snapshot.copy()
        return data

    def stop_renderers(self):
        self.automatic.reset()
        self.graph_panel.stop()
        for page in self.pages.values():
            if isinstance(page,LayoutPage):
                page.job.stop()

    def populate(self, data):
        self.stop_renderers()
        self.chat.reset_document()
        self.book = Book(data)
        with QSignalBlocker(self.draft):
            self.draft.setPlainText(data["draft"])
        with QSignalBlocker(self.tabs):
            self.tabs.clear()
            for widget in self.pages.values():
                widget.deleteLater()
            self.pages.clear()
            for uid in self.book.items:
                self.make_page(uid)
            self.tabs.setCurrentIndex(next((i for i, v in enumerate(self.book.items.values())
                                            if v["kind"] == "graph"), 0))
            if self.tabs.count()>5:
                self.tabs.isolate(self.tabs.currentIndex())
                self.tabs.history.clear()
        self.redraw(self.book.items)
        for obj in sorted(data.get("objects",[]),key=lambda o:bool(binding(o.get("plan",{})))):
            if "snapshot" in obj:
                uid = obj["id"]
                parent = self.pages if "joint" in obj["plan"] else self.pages.get(binding(obj["plan"]).get("upstream"))
                self.pages[uid].reopen(obj["snapshot"],self.book.items[obj["source"]],obj["plan"],parent,self.book.items)
                self.redraw(self.book.affected(uid))
        self.refresh()
        self.structure.emit()
        self.dirty = False

    def make_page(self, uid, prepared_report=None):
        obj = self.book.items[uid]
        if obj["kind"] == "table":
            page = Grid(obj)
            page.downstream = lambda:[self.book.items[k]["name"] for k in relatives(self.book.items,uid)[1]]
            page.edited.connect(lambda: self.edit_table(uid))
            page.itemSelectionChanged.connect(lambda: self.update_selection(page))
        elif obj["kind"] == "layout":
            page = LayoutPage(self,uid)
        elif obj["kind"] == "adjustment":
            page = Followup()
        elif obj["kind"] == "analysis":
            page = prepared_report or (Report() if "plan" in obj else ResultTable())
            if isinstance(page,Report):
                page.refreshed.connect(lambda: self.report_changed(uid,page))
        else:
            page = Preview()
        page.object_uid = uid
        self.pages[uid] = page
        self.tabs.addTab(page,obj["name"].replace("&","&&"))

    def edit_table(self, uid):
        table = self.pages[uid]
        cols,rows = table.state
        self.book.change(uid, rows=rows,layout=table.kind,headers=cols)
        self.automatic.changed(uid)
        self.update_branch(uid)

    def update_selection(self,page):
        if page is self.tabs.currentWidget():
            self.inline_button.setText("多级表头" if page.surface() is page else "切回原表")
            self.append_button.setText("追加行" if page.surface() is page else "增加重复")
            self.selection_info.setText("选区速览（含数值标签）\n"+page.summary())
            if hasattr(self,"current") and self.pages.get(self.current) is page:
                self.update_context()

    def update_context(self):
        page=self.table
        text="@ "+self.book.items[self.current]["name"]+f"  ·  {page.kind}  {page.rowCount()} × {page.columnCount()}"
        if self.tabs.currentWidget() is page and page.surface().selectedRanges():
            r=page.surface().selectedRanges()[0]
            if page.surface() is not page:
                text+=" · 子列"
            text+=f"   R{r.topRow()+1}C{r.leftColumn()+1}:R{r.bottomRow()+1}C{r.rightColumn()+1}"
        self.context.setText(text)

    def update_branch(self, uid):
        self.mark()
        self.redraw(self.book.affected(uid))
        self.refresh()

    def redraw(self, ids):
        ids = list(ids)
        for uid in ids:
            for key in self.book.layouts_for(uid):
                if key in self.pages:
                    self.pages[key].invalidate()
        for uid in ids:
            obj = self.book.items[uid]
            page = self.pages[uid]
            chain = self.book.lineage(uid)
            if len(chain)>1 and binding(self.book.items[chain[1]].get("plan",{})):
                upstream = upstream_ids(self.book.items[chain[1]]["plan"])
                shown = [chain[0],*upstream,*chain[1:]]
            else:
                shown = chain
            path = "  →  ".join(self.book.items[k]["name"] for k in shown)
            self.tabs.setTabToolTip(self.tabs.indexOf(page), path)
            if obj["kind"] in ("table","layout"):
                continue
            analysis = chain[1]
            if "plan" in self.book.items[analysis]:
                report = self.pages[analysis]
                if obj["kind"] == "analysis":
                    report.bind(path,self.book.versions.get(uid,0))
                elif obj["kind"]=="adjustment":
                    page.display(path,report.tables.get("Comparisons"),obj["correction"])
                else:
                    self.graph_panel.request(uid,report)
                    page.groups = []
                    page.problem = report.message.text()
                    page.update()
                continue
            result = self.book.result(analysis)
            error = self.book.items[analysis]["error"]
            if obj["kind"] == "graph":
                self.graph_panel.describe(uid,result,error)
                continue
            page.display(path, result, error)

    def refresh(self):
        if self.tabs.currentIndex() < 0:
            return
        self.current = self.tabs.currentWidget().object_uid
        self.chat.follow()
        book, uid = self.book, self.current
        chain = book.lineage(uid)
        is_layout = book.items[uid]["kind"]=="layout"
        self.layout_tools.setVisible(is_layout)
        self.related.setVisible(not is_layout)
        if is_layout:
            self.table = next(self.pages[k] for k,v in book.items.items() if v["kind"]=="table")
            self.analysis = self.plot = self.results = None
            for widget in (self.sheet_hint,self.preview_button,self.sample_button,self.selection_info,self.new_child,
                           self.picker,self.extract_button,self.manager_button,self.variant,self.graph_panel,self.rerun,self.export_graph,self.save_figure,
                           self.qc_button,self.pathway_button,self.adjust_button,self.correct,self.method_label,self.error,self.method_note,
                           self.style_label,self.chart,self.points):
                widget.hide()
            self.chat.pending = None
            self.chat.mini.hide()
            self.chat.preview.setEnabled(False)
            self.path_label.setText(book.items[uid]["name"])
            self.context.setText("@ "+book.items[uid]["name"]+" · Layout")
            self.layout_tools.bind(self.pages[uid])
            show_sections(self,"layout")
            self.pages[uid].update()
            return
        self.table = self.pages[chain[0]]
        kind = self.table.kind
        self.sheet_hint.setVisible(len(chain)==1)
        self.preview_button.setVisible(len(chain)==1)
        self.sample_button.setVisible(len(chain)==1 and kind in EXPRESSION_FORMATS)
        self.selection_info.setVisible(len(chain)==1)
        self.update_selection(self.table)
        self.sheet_hint.setText(kind + "  ·  " + FORMATS[kind][1]+"\n右键编辑行列或含表头粘贴。")
        self.update_context()
        pending = self.chat.pending
        if pending and pending.get("original",pending.get("stamp",(None,None))[1])!=uid:
            self.chat.mini.hide()
            self.chat.pending=None
            self.chat.preview.setEnabled(False)
        self.path_label.setText("  →  ".join(book.items[k]["name"] for k in chain))
        self.related.clear()
        self.related.addItem("跳转关联对象…",None)
        for arrow,keys in zip(("↑","↓"),relatives(book.items,uid)):
            for key in keys:
                obj = book.items[key]
                label = obj.get("layout") or obj["kind"].title()
                self.related.addItem(f"{arrow} {label} · "+obj["name"],key)
        self.related.setEnabled(self.related.count() > 1)
        self.new_child.setText(["＋ 从此表新建分析","＋ 从结果新建图形","＋ 复制图形"][len(chain)-1])
        analyses = chain[1:2] or book.children(uid)
        self.analysis = analyses[0] if len(analyses) == 1 else None
        graphs = [k for k in (chain[2:] or (book.children(self.analysis) if self.analysis else []))
                  if book.items[k]["kind"]=="graph"]
        self.results = self.pages.get(self.analysis)
        self.plot = self.pages.get(graphs[0]) if len(graphs) == 1 else None
        advanced = self.analysis and "plan" in book.items[self.analysis]
        adjusted = book.items[uid]["kind"]=="adjustment"
        for button in (self.pathway_button,self.qc_button):
            button.setVisible(bool(advanced and book.items[self.analysis]["plan"]["method"] in EXPRESSION))
            button.setEnabled(bool(advanced and self.results.snapshot))
        self.adjust_button.setVisible(bool(advanced and book.items[self.analysis]["plan"]["method"] in COMPARE))
        self.correct.setVisible(adjusted)
        if adjusted:
            self.new_child.setText("＋ 复制校正分析")
            with QSignalBlocker(self.correct):
                self.correct.setCurrentText(book.items[uid]["correction"])
        self.rerun.setVisible(bool(advanced))
        self.export_graph.setVisible(bool(advanced and book.items[uid]["kind"]=="graph"))
        self.export_graph.setEnabled(bool(advanced and self.results.snapshot))
        self.save_figure.setVisible(bool(advanced and book.items[uid]["kind"]=="graph"))
        self.save_figure.setEnabled(self.export_graph.isEnabled())
        joint = bool(advanced and book.items[self.analysis]["plan"]["method"]=="joint")
        self.extract_button.setVisible(joint)
        self.extract_button.setEnabled(bool(joint and self.results.snapshot and self.results.tables.get("Intersection")))
        self.manager_button.setVisible(book.items[chain[0]].get("layout") in ("Counts","LogExpression"))
        self.picker.setVisible(book.items[uid]["kind"] in ("analysis","graph") or
                               (book.items[uid]["kind"]=="table" and book.items[uid].get("layout","Long") in ("Long","Column")))
        self.variant.setVisible(book.items[uid]["kind"] in ("analysis","graph"))
        self.new_child.setVisible(book.items[uid]["kind"] not in ("analysis","graph"))
        if book.items[uid]["kind"]=="graph":
            self.graph_panel.bind(book.items[uid],book.items[self.analysis],self.results)
        else:
            self.graph_panel.hide()
        if advanced:
            self.rerun.setEnabled(self.results.job is None)
        for field in (self.error,self.method_label,self.method_note):
            field.setVisible(bool(self.analysis) and not advanced)
        if self.analysis and not advanced:
            obj = book.items[self.analysis]
            self.method_label.setText(f"{obj['name']}  ·  修改将同步到 {len(book.children(self.analysis))} 张图")
            with QSignalBlocker(self.error):
                self.error.setCurrentText(obj["error"])
            self.method_note.setText("Median [Q1, Q3] · 四分位区间描述分布" if obj["error"] == "IQR"
                                     else "Mean ± "+obj["error"]+" · 按独立观测计算")
        for field in (self.chart,self.points,self.style_label):
            field.setVisible(len(chain) == 3 and not advanced)
        if len(chain) == 3 and not advanced:
            with QSignalBlocker(self.chart), QSignalBlocker(self.points):
                self.points.setChecked(book.items[uid]["points"])
                self.chart.setCurrentIndex(STYLES.index(book.items[uid]["style"]))
        show_sections(self,book.items[uid]["kind"],advanced)
        self.plugin_summary(book.items[chain[0]]["rows"])

    def follow(self, index):
        uid = self.related.itemData(index)
        if uid in self.pages:
            self.tabs.setCurrentWidget(self.pages[uid])

    def make_sample_sheet(self):
        from sample_design import sample_rows
        from uuid import uuid4
        matrix = self.book.items[self.current]
        if layout(matrix) not in EXPRESSION_FORMATS:
            return
        try:
            rows = sample_rows(headers(matrix))
            used = {v["name"].casefold() for v in self.book.items.values()}
            base = matrix["name"][:50]+" · SampleInfo"
            name = base
            i = 1
            while name.casefold() in used:
                i += 1
                name = f"{base} {i}"
            uid = self.book.put(dict(kind="table",layout="SampleInfo",name=name,id=str(uuid4()),
                                     headers=FORMATS["SampleInfo"][0].copy(),rows=rows))
            self.make_page(uid)
            self.mark()
            self.tabs.setCurrentWidget(self.pages[uid])
            self.structure.emit()
        except ValueError as exc:
            QMessageBox.warning(self.tabs,"无法生成样本表",str(exc))

    def new_sheet(self):
        used = {x["name"].casefold() for x in self.book.items.values()}
        i = 1
        while f"data {i}" in used:
            i += 1
        dialog = NewSheet(self.tabs, f"Data {i}")
        if dialog.exec():
            try:
                uid = self.book.sheet(dialog.name.text(),dialog.kind.currentText())
                self.make_page(uid)
                self.mark()
                self.redraw([uid])
                with QSignalBlocker(self.tabs):
                    self.tabs.setCurrentWidget(self.pages[uid])
                self.refresh()
                self.structure.emit()
            except ValueError as exc:
                QMessageBox.warning(self.tabs,"未创建表格",str(exc))
        dialog.deleteLater()

    def report_changed(self,uid,page):
        if self.pages.get(uid) is page:
            if page.job is not None:
                self.automatic.queue.pop(uid,None)
                self.automatic.notes.pop(uid,None)
            if page.snapshot:
                self.mark()
            self.redraw(self.book.affected(uid))
            self.refresh()

    def save_current_figure(self):
        page = self.pages[self.current]
        if isinstance(self.results,Report):
            self.results.save_figure(page.rendered)
        elif page.rendered:
            Report.export_file(self,page.rendered)

    def export_current_graph(self):
        page = self.pages[self.current]
        self.results.save(rendered=page.rendered)

    def new_variant(self):
        self.graph_panel.warm()
        uid = self.linked_graph(self.analysis,True)
        self.redraw([uid])
        self.tabs.setCurrentWidget(self.pages[uid])
        self.structure.emit()

    def linked_graph(self,analysis,create=False):
        if not create:
            for child in self.book.children(analysis):
                if self.book.items[child]["kind"]=="graph":
                    return child
        base = self.book.items[analysis]["name"][:60]+" · Graph"
        used = {v["name"].casefold() for v in self.book.items.values()}
        name = base
        i = 1
        while name.casefold() in used:
            i += 1
            name = f"{base} {i}"
        if create and self.book.items[self.current]["kind"]=="graph":
            graph = self.book.copy(self.current,name)
        else:
            graph = self.book.create("graph",name,analysis)
        self.make_page(graph)
        self.mark()
        return graph

    def graph(self):
        if self.book.items[self.current]["kind"]=="layout":
            return self.layout_tools.graphs.showPopup()
        chain = self.book.lineage(self.current)
        if len(chain)==1:
            kind = self.table.kind
            preset = {"Column":"games","Long":"games","Pairs":"pair_py",
                      "Intervals":"intervals","XY":"fit","Grouped":"factorial","ThreeWay":"three",
                      "Counts":"deseq2","LogExpression":"limma_log",
                      "GroupedMatrix":"pca","Matrix":"pearson","Volcano":"volcano","Forest":"forest","Enrichment":"enrich"}.get(kind,"describe")
            return self.analyze(preset=preset,graph=True)
        if self.book.items[self.current]["kind"]=="graph":
            self.graph_panel.warm()
            self.side.setCurrentIndex(0)
            self.graph_panel.base.expand()
            self.graph_panel.title.setFocus()
            return
        uid = self.linked_graph(chain[1])
        self.redraw([uid])
        self.tabs.setCurrentWidget(self.pages[uid])
        self.structure.emit()

    def pathway(self,uid=None,qc=False):
        from qc_dialog import QCDialog
        from pathway_dialog import PathwayDialog
        previous = self.book.items[uid]["plan"] if uid else None
        source = binding(previous)["upstream"] if previous else self.analysis
        if previous:
            qc = "qc" in previous
        report = self.pages[source]
        if not report.snapshot:
            QMessageBox.warning(self.tabs,"需要差异结果","请先运行 "+self.book.items[source]["name"])
            return
        dialog = (QCDialog if qc else PathwayDialog)(self,source,previous)
        try:
            if not dialog.exec():
                return
            plan = dialog.plan()
            table = self.book.items[source]["source"]
            request = prepare_input(self.book.items[table],plan,report)
            if uid:
                name = self.book.items[uid]["name"]
            else:
                base = "Expression QC" if qc else plan["pathway"]["library"]+" · "+plan["method"].upper()
                used = {o["name"].casefold() for o in self.book.items.values()}
                i = 1
                while f"{base} {i}".casefold() in used:
                    i += 1
                name = f"{base} {i}"
            target = self.book.analysis(table,name,plan,uid)
            if not uid:
                self.make_page(target)
            selected = self.linked_graph(target) if not uid else target
            self.update_branch(target)
            self.tabs.setCurrentWidget(self.pages[selected])
            self.structure.emit()
            self.pages[target].start(request,table)
        except (ValueError,KeyError) as exc:
            QMessageBox.warning(self.tabs,"无法运行下游分析",str(exc))
        finally:
            dialog.deleteLater()

    def manage_contrasts(self,uid=None):
        from contrast_manager import manage
        manage(self,uid)

    def analyze(self,uid=None,preset=None,graph=False):
        if uid and "joint" in self.book.items[uid].get("plan",{}):
            return self.manage_contrasts(uid)
        if uid and binding(self.book.items[uid].get("plan",{})):
            return self.pathway(uid)
        preferred = None
        if self.book.items[self.current].get("layout")=="SampleInfo":
            preferred = self.current
            from sample_design import align
            candidates = [(k,v) for k,v in self.book.items.items() if v.get("layout") in EXPRESSION_FORMATS]
            matrix = candidates[0][0] if candidates else None
            for key,table in candidates:
                try:
                    align(headers(table),self.book.items[preferred])
                except ValueError:
                    continue
                matrix = key
                break
            if not matrix:
                QMessageBox.information(self.tabs,"需要表达矩阵","请先新建 Counts 或 LogExpression，再关联此样本表")
                return
            self.tabs.setCurrentWidget(self.pages[matrix])
            preset = None
        dialog = Analyze(self,uid)
        dialog.preferred_sheet = preferred
        if preferred:
            dialog.configure_design()
        if preset:
            dialog.method.setCurrentIndex(dialog.method.findData(preset))
        if graph:
            dialog.setWindowTitle("Graph · 创建关联图形")
            dialog.make_graph.setChecked(True)
            dialog.make_graph.setEnabled(False)
            dialog.make_graph.hide()
            dialog.run.setText("运行并打开图形")
        if dialog.exec():
            target = dialog.target
            obj = self.book.items[target]
            if target not in self.pages:
                self.make_page(target)
            page = self.pages[target]
            selected = target
            if graph and uid:
                selected = self.current
            elif graph or (not uid and dialog.make_graph.isChecked()):
                selected = self.linked_graph(target)
            self.tabs.setTabText(self.tabs.indexOf(page),obj["name"].replace("&","&&"))
            self.redraw(self.book.affected(target))
            with QSignalBlocker(self.tabs):
                self.tabs.setCurrentWidget(self.pages[selected])
            self.mark()
            self.refresh()
            self.structure.emit()
            if "plan" in obj:
                page.start(prepare_input(self.book.items[obj["source"]],obj["plan"],items=self.book.items),obj["source"])
        dialog.deleteLater()

    def running(self):
        return any(isinstance(p,Report) and p.job is not None for p in self.pages.values())

    def set_correction(self,method):
        self.book.change(self.current,correction=method)
        self.update_branch(self.current)

    def next_object(self):
        op = {"table":"analyze","analysis":"graph","graph":"copy","adjustment":"copy"}[self.book.items[self.current]["kind"]]
        self.manage(op)

    def method(self, value):
        if self.analysis:
            self.book.change(self.analysis, error=value)
            self.update_branch(self.analysis)

    def appearance(self):
        uid = self.current
        if self.book.items[uid]["kind"] == "graph":
            from copy import deepcopy
            obj = deepcopy(self.book.items[uid])
            fine = obj.get("appearance",{}).get("fine",{})
            if self.sender() is self.chart:
                fine.pop("layers",None)
                fine.pop("native",None)
            else:
                for group in fine.get("layers",{}).values():
                    if "points" in group:
                        group.remove("points")
                    if self.points.isChecked():
                        group.append("points")
                    elif set(group)=={"no_error","no_center"}:
                        group.clear()
            obj.update(style=STYLES[self.chart.currentIndex()],points=self.points.isChecked())
            self.graph_panel.apply_change(obj,refresh=True)

    def rename_tab(self, index):
        if index >= 0:
            self.tabs.setCurrentIndex(index)
            self.manage("rename")

    def choose_source(self, kind, preferred):
        options = {v["name"]:k for k,v in self.book.items.items() if v["kind"] == PARENT[kind]}
        if kind=="adjustment":
            options = {n:k for n,k in options.items() if self.book.items[k].get("plan",{}).get("method") in COMPARE}
        if not options:
            raise ValueError("请先从数据表新建分析")
        names = list(options)
        default = list(options.values()).index(preferred) if preferred in options.values() else 0
        label = "数据表" if kind == "analysis" else "分析结果"
        name, ok = QInputDialog.getItem(self.tabs,"选择来源",label,names,default,False)
        return options[name] if ok else None

    def manage(self, op):
        if op == "sheet":
            return self.new_sheet()
        if op == "analyze":
            return self.analyze()
        book, uid = self.book, self.current
        obj = book.items[uid]
        kind = obj["kind"]
        try:
            if op == "remove":
                if isinstance(self.pages[uid],Report) and self.pages[uid].job is not None:
                    raise ValueError("此分析正在运行，请稍后再移除")
                if book.layouts_for(uid):
                    raise ValueError("请先从以下 Layout 移除该分图："+"、".join(book.items[k]["name"] for k in book.layouts_for(uid)))
                if book.children(uid):
                    raise ValueError("此对象仍被引用，请先更改下游来源：" +
                                     "、".join(book.items[k]["name"] for k in book.children(uid)))
                if QMessageBox.question(self.tabs, "移除对象", f"确认从项目移除 {obj['name']}？",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                    return
                book.remove(uid)
                with QSignalBlocker(self.tabs):
                    page = self.pages.pop(uid)
                    if isinstance(page,LayoutPage):
                        page.job.stop()
                    self.tabs.removeTab(self.tabs.indexOf(page))
                    page.deleteLater()
                target = obj.get("source",next(iter(self.pages)))
            elif op == "link":
                if kind=="layout":
                    raise ValueError("可直接拖入图形或移除选中分图")
                if kind == "table":
                    raise ValueError("原始数据表没有上游来源")
                source = self.choose_source(kind,obj["source"])
                if not source or source == obj["source"]:
                    return
                target = book.change(uid,source=source)
            else:
                source = None
                if op in PARENT:
                    chain = book.lineage(uid)
                    preferred = chain[0] if op == "analysis" else self.analysis
                    source = self.choose_source(op,preferred)
                    if not source:
                        return
                if op in ("rename","copy","branch"):
                    suggested = obj["name"] + (" 副本" if op != "rename" else "")
                else:
                    used = {v["name"].casefold() for v in book.items.values()}
                    i = 1
                    while f"{TITLES[op]} {i}".casefold() in used:
                        i += 1
                    suggested = f"{TITLES[op]} {i}"
                name, ok = QInputDialog.getText(self.tabs,"项目对象","名称",text=suggested)
                if not ok:
                    return
                if op == "rename":
                    target = book.change(uid,name=name.strip())
                    self.tabs.setTabText(self.tabs.currentIndex(),name.strip().replace("&","&&"))
                elif op == "copy":
                    target = book.copy(uid,name)
                elif op == "branch":
                    target = book.copy_branch(uid,name)
                else:
                    target = book.create(op,name,source,self.default_error)
                for key in book.items:
                    if key not in self.pages:
                        self.make_page(key)
            if op=="layout":
                self.side.setCurrentIndex(0)
                if hasattr(self.tabs.window(),"visibility"):
                    self.tabs.window().visibility[-1].setChecked(True)
            self.mark()
            self.redraw(book.affected(target))
            with QSignalBlocker(self.tabs):
                self.tabs.setCurrentWidget(self.pages[target])
            self.refresh()
            self.structure.emit()
        except ValueError as exc:
            QMessageBox.warning(self.tabs,"未更改项目",str(exc))
