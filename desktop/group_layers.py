"""Per-series overlays. Statistical intervals are independent of decorative layers."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout,QLabel,QCheckBox,QPushButton
from inspector import Section

FIELDS = {"points":"点","bar":"柱","box":"箱","density":"密度","half":"半幅"}
PRESETS = {"dot":[],"bar":["bar"],"box":["box"],"violin":["density"],"raincloud":["box","density","half"]}


def layers(obj,name):
    kind = obj.get("appearance",{}).get("view")
    base = PRESETS.get(kind,[]) + ["points"] if kind in ("points","raincloud","box","violin") else (
        PRESETS[obj["style"]]+(["points"] if obj["points"] else []))
    return obj.get("appearance",{}).get("fine",{}).get("layers",{}).get(name,base)


class Layers(Section):
    def __init__(self,panel):
        super().__init__("分组图层 · 自由叠加")
        self.panel = panel
        tip = QLabel("勾选整列或单组，始终保留中心值与区间。半幅仅作用于密度。")
        tip.setWordWrap(True)
        self.content.addWidget(tip)
        self.cells = QGridLayout()
        self.cells.setHorizontalSpacing(5)
        self.content.addLayout(self.cells)
        reset = QPushButton("还原为当前图型")
        reset.clicked.connect(lambda:self.commit({}))
        self.content.addWidget(reset)

    def bind(self,obj,names):
        self.setVisible(bool(names))
        self.obj,self.names = obj,names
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
            flags = [key in layers(self.obj,n) for n in self.names]
            for n,on in zip(self.names,flags):
                self.boxes[n,key].setChecked(on)
            master = self.boxes[None,key]
            master.setTristate(any(flags) and not all(flags))
            master.setCheckState(Qt.CheckState.PartiallyChecked if master.isTristate() else
                                 Qt.CheckState.Checked if all(flags) else Qt.CheckState.Unchecked)

    def toggle(self,name,key,on):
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
        self.panel.fine.set_value("layers",mapping)
        self.obj = self.panel.doc.book.items[self.panel.doc.current]
        self.sync()
