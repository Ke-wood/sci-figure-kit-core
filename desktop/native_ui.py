"""Graph-local layer overrides, committed in one undo step."""
from copy import deepcopy
from PySide6.QtWidgets import (QDialog,QFormLayout,QCheckBox,QLabel,QSpinBox,
                               QPushButton,QColorDialog,QDialogButtonBox,QComboBox)
from PySide6.QtGui import QColor
from native_layers import LABELS,LIMITS,switch,visible,validate
from group_layers import layers


def entries(panel):
    section = panel.layers
    if not getattr(section,"names",[]):
        return
    fine = panel.fine.data
    native = fine.get("native",{})
    for name in section.names:
        flags = layers(section.obj,name)
        for role,title in LABELS.items():
            if role!="sig":
                yield role+":"+name,("● " if visible(flags,role) else "○ ")+name+" · "+title
    if section.has_sig:
        show = not native.get("sig",{}).get("hidden")
        if panel.fine.method in ("games","tukey"):
            show &= bool(fine.get("posthoc"))
        yield "sig:",("● " if show else "○ ")+"显著性 · 已有比较"


def commit(panel,role,names,on,spec):
    section = panel.layers
    obj = panel.doc.book.items[panel.doc.current]
    style = deepcopy(obj.get("appearance") or section.obj["appearance"])
    fine = style["fine"] = deepcopy(panel.fine.data)
    native = fine.setdefault("native",{})
    if role=="sig":
        if panel.fine.method in ("games","tukey"):
            fine["posthoc"] = on
        elif not on:
            spec = dict(spec,hidden=True)
        native["sig"] = spec
        if not spec:
            native.pop("sig")
    else:
        groups = native.setdefault("groups",{})
        for name in names:
            flags = layers(section.obj,name)
            if visible(flags,role)!=on:
                fine.setdefault("layers",{})[name] = switch(flags,role,on)
            roles = groups.setdefault(name,{})
            if spec:
                roles[role] = spec.copy()
            else:
                roles.pop(role,None)
            if not roles:
                groups.pop(name)
        if not groups:
            native.pop("groups")
    validate(native)
    if not native:
        fine.pop("native")
    panel.apply_change(dict(obj,appearance=style),refresh=True)


class Editor(QDialog):
    def __init__(self,panel,key):
        super().__init__(panel)
        self.panel = panel
        role,name = key.split(":",1)
        self.role,self.name = role,name
        self.setWindowTitle("原生图层 · "+LABELS[role])
        form = QFormLayout(self)
        fine = panel.fine.data
        native = fine.get("native",{})
        self.show_layer = QCheckBox("显示图层")
        if role=="sig":
            spec = native.get("sig",{})
            on = not spec.get("hidden") and (panel.fine.method not in ("games","tukey") or fine.get("posthoc",False))
            form.addRow(QLabel("仅显示已保存的比较，沿用原校正与显著性规则。"))
        else:
            spec = native.get("groups",{}).get(name,{}).get(role,{})
            on = visible(layers(panel.layers.obj,name),role)
            self.scope = QComboBox()
            self.scope.addItem(name)
            self.scope.addItem("全部组 · 覆盖本层样式与显隐")
            form.addRow("应用到",self.scope)
        self.show_layer.setChecked(on)
        form.addRow(self.show_layer)
        self.color = QPushButton(spec.get("ink","自动"))
        self.color.clicked.connect(self.pick)
        form.addRow("颜色",self.color)
        self.fields = {}
        for k,title in dict(alpha="不透明度 (%)",stroke="线宽 (0.1 pt)",z="层级 · 大值在前").items():
            spin = self.fields[k] = QSpinBox()
            spin.setRange(LIMITS[k][0]-1,LIMITS[k][1])
            spin.setSpecialValueText("自动")
            spin.setValue(spec.get(k,spin.minimum()))
            form.addRow(title,spin)
        self.packing = None
        if role!="sig" and panel.fine.method in ("welch","oneway","welch_anova"):
            for k,title in (("shift","横移 · 组距 %"),("scale","宽度或大小 %")):
                spin = self.fields[k] = QSpinBox()
                spin.setRange(*LIMITS[k])
                spin.setValue(spec.get(k,100 if k=="scale" else 0))
                form.addRow(title,spin)
            if role=="points":
                self.packing = QComboBox()
                for value,label in zip(("jitter","swarm","strip","center","right","left"),
                                       ("抖动","蜂群","横排","居中","右侧空心","左侧空心")):
                    self.packing.addItem(label,value)
                self.packing.setCurrentIndex(self.packing.findData(spec.get("packing","jitter")))
                form.addRow("散点排布",self.packing)
        reset = QPushButton("还原本层外观")
        reset.clicked.connect(self.reset)
        form.addRow(reset)
        self.note = QLabel("关闭误差线后请复核图注。" if role=="error" else "")
        form.addRow(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def pick(self):
        c = QColorDialog.getColor(QColor(self.color.text() if self.color.text()!="自动" else "#226699"),self)
        if c.isValid():
            self.color.setText(c.name())

    def reset(self):
        self.color.setText("自动")
        if self.packing:
            self.packing.setCurrentIndex(0)
        for k,spin in self.fields.items():
            spin.setValue(dict(shift=0,scale=100).get(k,spin.minimum()))

    def apply(self):
        spec = {k:s.value() for k,s in self.fields.items() if s.value()!=dict(shift=0,scale=100).get(k,s.minimum())}
        if self.packing and self.packing.currentIndex():
            spec["packing"] = self.packing.currentData()
        if self.color.text()!="自动":
            spec["ink"] = self.color.text()
        names = self.panel.layers.names if self.role!="sig" and self.scope.currentIndex() else [self.name]
        try:
            commit(self.panel,self.role,names,self.show_layer.isChecked(),spec)
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.accept()
