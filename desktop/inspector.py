"""Collapsible controls. Only the current editor contributes to the scroll height."""
from PySide6.QtCore import Qt,QSize
from PySide6.QtWidgets import (QWidget,QToolButton,QVBoxLayout,QFormLayout,
                               QStackedWidget,QSizePolicy)


class Section(QWidget):
    def __init__(self,title,form=False):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        box = QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        box.setSpacing(2)
        self.header = QToolButton()
        self.header.setObjectName("section")
        self.header.setCheckable(True)
        self.header.setText(title)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.body = QWidget()
        self.content = QFormLayout(self.body) if form else QVBoxLayout(self.body)
        self.content.setContentsMargins(3,4,3,5)
        self.content.setSpacing(5)
        box.addWidget(self.header)
        box.addWidget(self.body)
        self.header.toggled.connect(self.expand)
        self.header.setChecked(True)

    def expand(self,on=True):
        self.header.setChecked(on)
        self.header.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.body.setVisible(on)


class EditorStack(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.currentChanged.connect(lambda *_:self.updateGeometry())
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)

    def sizeHint(self):
        page = self.currentWidget()
        return page.sizeHint() if page else QSize(0,0)

    def minimumSizeHint(self):
        page = self.currentWidget()
        return page.minimumSizeHint() if page else QSize(0,0)


def organize(doc,layout):
    from PySide6.QtWidgets import QHBoxLayout,QPushButton
    tools = QWidget()
    row = QHBoxLayout(tools)
    row.setContentsMargins(0,0,0,0)
    for label,fn in (("列管理…",lambda:doc.table.columns_dialog()),
                     ("追加行",lambda:doc.table.safe(lambda:doc.table.resize_grid("append")
                        if doc.table.surface() is doc.table else doc.table.inline.add_repeat())),
                     ("Analyze…",lambda:doc.analyze())):
        button = QPushButton(label)
        if label=="追加行":
            doc.append_button = button
        button.clicked.connect(fn)
        row.addWidget(button)
    layout.addWidget(doc.picker)
    doc.replicate_button = QPushButton("分组与重复…")
    switches = QWidget()
    group_row = QHBoxLayout(switches)
    group_row.setContentsMargins(0,0,0,0)
    doc.inline_button = QPushButton("多级表头")
    doc.inline_button.clicked.connect(lambda:doc.table.safe(doc.table.toggle_inline))
    group_row.addWidget(doc.inline_button)
    group_row.addWidget(doc.replicate_button)
    doc.group_switches = switches
    from linked_status import LinkedStatus
    doc.linked_status = LinkedStatus(doc)
    cleanup = QPushButton("清洗选区…")
    cleanup.clicked.connect(lambda:doc.table.safe(doc.table.cleanup))
    doc.replicate_button.clicked.connect(lambda:doc.table.safe(doc.table.replicates_dialog))
    from layer_tree import Layers
    doc.layer_tree = Layers(doc)
    from live_proof import Proof
    doc.live_proof = Proof(doc)
    groups = [
        ("objects","图层树 · 选择与对齐",(doc.layer_tree,)),
        ("proof","实时出版预览",(doc.live_proof,)),
        ("table","数据表与选区",(tools,switches,doc.linked_status,doc.sheet_hint,doc.selection_info,cleanup,doc.preview_button,doc.sample_button)),
        ("links","来源与关联",(doc.path_label,doc.related,doc.new_child,doc.variant,doc.manager_button,doc.extract_button)),
        ("stats","分析设置",(doc.method_label,doc.error,doc.method_note,
                             doc.rerun,doc.qc_button,doc.pathway_button,doc.adjust_button,doc.correct)),
        ("basic","描述统计图",(doc.style_label,doc.chart,doc.points)),
        ("layout","组合画布",(doc.layout_tools,)),
        ("export","导出",(doc.save_figure,doc.export_graph)),
    ]
    doc.sections = {}
    layout.removeWidget(doc.graph_panel)
    for key,title,widgets in groups:
        section = doc.sections[key] = Section(title)
        for widget in widgets:
            layout.removeWidget(widget)
            section.content.addWidget(widget)
        if key=="stats":
            layout.addWidget(doc.graph_panel)
        layout.addWidget(section)
    doc.sections["links"].expand(False)
    doc.sections["objects"].expand(False)
    doc.sections["proof"].expand(False)
    doc.sections["stats"].expand(False)


def show_sections(doc,kind,advanced=False):
    visible = {"links"}
    if kind in ("graph","layout"):
        visible.add("objects")
        visible.add("proof")
    if kind=="table":
        visible.add("table")
        doc.linked_status.update_state()
        doc.group_switches.setVisible(doc.table.kind in ("Column","Grouped"))
    if kind=="layout":
        visible.add("layout")
    if kind=="graph":
        if not advanced:
            visible.add("basic")
        if not doc.save_figure.isHidden():
            visible.add("export")
    if doc.analysis and kind!="layout":
        visible.add("stats")
    if getattr(doc,"inspected_kind",None)!=kind:
        doc.sections["links"].expand(kind in ("table","analysis","adjustment"))
        doc.sections["stats"].expand(kind in ("analysis","adjustment"))
        doc.side.widget(0).verticalScrollBar().setValue(0)
        doc.inspected_kind = kind
    for key,section in doc.sections.items():
        section.setVisible(key in visible)
    doc.inspector_title.setText(doc.book.items[doc.current]["name"])
    doc.side.widget(0).bind(kind)
