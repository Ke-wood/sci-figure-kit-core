"""Per-series overlays. Statistical intervals are independent of decorative layers."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout,QLabel,QCheckBox,QPushButton,QComboBox,QHBoxLayout
from inspector import Section

FIELDS = {"points":"点","bar":"柱","box":"箱","density":"密度","half":"半幅","no_center":"中心","no_error":"误差"}
HIDDEN = {"no_center","no_error"}
PRESETS = {"dot":[],"bar":["bar"],"box":["box"],"violin":["density"],"raincloud":["box","density","half"]}


def layers(obj,name):
    kind = obj.get("appearance",{}).get("view")
    base = PRESETS.get(kind,[]) + ["points"] if kind in ("points","raincloud","box","violin","bar","dot") else (
        PRESETS[obj["style"]]+(["points"] if obj["points"] else []))
    fine = obj.get("appearance",{}).get("fine",{})
    flags = fine.get("layers",{}).get(name,base)
    if "density" in flags and "half" not in flags and fine.get("native",{}).get("groups",{}).get(name,{}).get("density",{}).get("wing"):
        return [*flags,"half"]
    return flags


class Layers(Section):
    def __init__(self,panel):
        super().__init__("分组图层 · 自由叠加")
        self.panel = panel
        self.names = []
        self.has_sig = False
        tip = QLabel("点为原始观测，中心为统计量标记。默认保留误差，快捷组合可关闭。")
        row = QHBoxLayout()
        self.scope = QComboBox()
        self.scope.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scope.setMinimumContentsLength(4)
        row.addWidget(self.scope,1)
        self.quick = QComboBox()
        self.quick.addItem("快速组合…",None)
        for label,keys in [("仅散点",["points"]),("仅柱",["bar"]),("仅箱线",["box"]),
                           ("柱＋箱线",["bar","box"]),("散点＋柱",["points","bar"]),
                           ("散点＋箱线",["points","box"]),("仅中心＋误差",[])]:
            self.quick.addItem(label,keys)
        self.quick.activated.connect(self.preset)
        row.addWidget(self.quick,1)
        self.content.addLayout(row)
        tip.setWordWrap(True)
        self.content.addWidget(tip)
        self.cells = QGridLayout()
        self.cells.setHorizontalSpacing(5)
        self.content.addLayout(self.cells)
        reset = QPushButton("还原为当前图型")
        reset.clicked.connect(lambda:self.commit({}))
        self.content.addWidget(reset)
        self.compose = QPushButton("系列、左右错位与坐标轴…")
        self.compose.clicked.connect(self.edit_series)
        self.content.addWidget(self.compose)
        self.legend = QCheckBox("显示可拖动组色图例")
        self.legend.clicked.connect(lambda checked:self.panel.fine.set_value("group_legend",checked or None))
        self.content.addWidget(self.legend)

    def edit_series(self):
        from composition_ui import Compose
        Compose(self.panel,self.names).exec()

    def bind(self,obj,names):
        self.setVisible(bool(names))
        self.obj,self.names = obj,names
        self.scope.clear()
        self.scope.addItem("全部组",None)
        for name in names:
            self.scope.addItem(name,name)
        self.compose.setVisible(obj.get("appearance",{}).get("view")=="original")
        self.legend.setVisible(obj.get("appearance",{}).get("view")=="original")
        self.legend.setChecked(self.panel.fine.data.get("group_legend",False))
        while self.cells.count():
            w = self.cells.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.boxes = {}
        for i,name in enumerate([None]+names):
            label = QLabel("全部" if i==0 else name)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setToolTip(label.text())
            label.setWordWrap(True)
            label.setMinimumWidth(38)
            label.setMaximumWidth(96)
            self.cells.addWidget(label,i+1,0)
            for j,(key,caption) in enumerate(FIELDS.items(),1):
                if not i:
                    self.cells.addWidget(QLabel(caption),0,j)
                b = self.boxes[name,key] = QCheckBox()
                b.setToolTip((name or "全部")+" · "+caption)
                self.cells.addWidget(b,i+1,j)
                b.clicked.connect(lambda on,n=name,k=key:self.toggle(n,k,on))
        self.sync()

    def sync(self):
        for key in FIELDS:
            flags = [(key in layers(self.obj,n)) != (key in HIDDEN) for n in self.names]
            for n,on in zip(self.names,flags):
                self.boxes[n,key].setChecked(on)
            master = self.boxes[None,key]
            master.setTristate(any(flags) and not all(flags))
            master.setCheckState(Qt.CheckState.PartiallyChecked if master.isTristate() else
                                 Qt.CheckState.Checked if all(flags) else Qt.CheckState.Unchecked)

    def preset(self,index):
        keys = self.quick.itemData(index)
        self.quick.setCurrentIndex(0)
        if keys is None:
            return
        mapping = self.panel.fine.data.get("layers",{}).copy()
        name = self.scope.currentData()
        for n in ([name] if name else self.names):
            mapping[n] = sorted(set(keys)|HIDDEN) if keys else []
        self.commit(mapping)

    def toggle(self,name,key,on):
        if key in HIDDEN:
            on = not on
        mapping = self.panel.fine.data.get("layers",{}).copy()
        for n in ([name] if name else self.names):
            group = set(layers(self.obj,n))
            if on:
                group.add(key)
                if key=="half":
                    group.add("density")
            else:
                group.discard(key)
                if key=="density":
                    group.discard("half")
            mapping[n] = sorted(group)
        self.commit(mapping)

    def commit(self,mapping):
        if any(set(v)==HIDDEN for v in mapping.values()):
            self.panel.note.setText("请先添加其他图层，或直接选择快速组合")
            self.sync()
            return
        from copy import deepcopy
        fine = self.panel.fine
        native = deepcopy(fine.data.get("native",{}))
        for name,roles in native.get("groups",{}).items():
            if not mapping or (name in mapping and "half" not in mapping[name]):
                roles.get("density",{}).pop("wing",None)
        if native:
            fine.data["native"] = native
        fine.set_value("layers",mapping)
        self.obj = self.panel.doc.book.items[self.panel.doc.current]
        self.sync()
