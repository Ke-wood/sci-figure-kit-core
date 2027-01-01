"""Draft layer order per target group. No observations or comparisons are copied."""
from copy import deepcopy
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,
    QListWidget,QListWidgetItem,QAbstractItemView,QPushButton,QDialogButtonBox)
from group_layers import layers
from native_layers import LABELS,visible,validate
from native_ui import publish

KEY = Qt.ItemDataRole.UserRole


def configured(obj):
    fine = obj.get("appearance",{}).get("fine",{})
    native = fine.get("native",{})
    return sorted(set(fine.get("layers",{}))|set(native.get("groups",{}))|
                  {t["group"] for t in native.get("extra",[])})


def transfer(fine,target,source,name,geometry):
    src = source["appearance"]["fine"].get("native",{})
    flags = list(layers(source,name))
    native = fine.setdefault("native",{})
    groups = native.setdefault("groups",{})
    roles = groups[target] = deepcopy(src.get("groups",{}).get(name,{}))
    if not geometry:
        for spec in roles.values():
            for k in ("shift","scale","packing"):
                spec.pop(k,None)
    fine.setdefault("layers",{})[target] = flags
    from native_bundles import membership,editable
    editable(fine,[k for k in membership(fine) if k.split(":",1)[1]==target])
    native["extra"] = [t for t in native.get("extra",[]) if t["group"]!=target]
    for item in src.get("extra",[]):
        if item["group"]==name:
            clone = dict(deepcopy(item),group=target)
            clone.pop("uid",None)
            native["extra"].append(clone)
    validate(native)


class Stack(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel = panel
        self.fine = deepcopy(panel.fine.data)
        self.native = self.fine.setdefault("native",{})
        self.extra = self.native.setdefault("extra",[])
        self.setWindowTitle("原生图层 · 组内排序")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        self.group = QComboBox()
        self.group.addItems(panel.layers.names)
        layout.addWidget(self.group)
        layout.addWidget(QLabel("拖动排序，上方在前。副本复用同一组数据，样本量不变。"))
        self.list = QListWidget()
        self.list.setMinimumHeight(310)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.model().rowsMoved.connect(self.reorder)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        layout.addLayout(row)
        for label,fn in [("添加所选层的副本",self.duplicate),("移除所选副本",self.remove)]:
            button = QPushButton(label)
            row.addWidget(button)
            button.clicked.connect(fn)
        self.sources = QComboBox()
        doc = panel.doc
        for uid,obj in doc.book.items.items():
            if obj["kind"]=="graph" and uid!=doc.current:
                for name in configured(obj):
                    self.sources.addItem(obj["name"]+" · "+name,(uid,name))
        layout.addWidget(self.sources)
        borrow = QPushButton("用来源组的图层替换当前组配置")
        borrow.setEnabled(bool(self.sources.count()))
        self.sources.setPlaceholderText("项目中暂无其他已配置原生图层的图")
        borrow.clicked.connect(self.borrow)
        layout.addWidget(borrow)
        self.note = QLabel("不复制数据、比较或误差定义。应用后双击图层树中的副本调节样式。")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.group.currentTextChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.name = self.group.currentText()
        self.list.clear()
        flags = self.fine.get("layers",{}).get(self.name,layers(self.panel.layers.obj,self.name))
        styles = self.native.get("groups",{}).get(self.name,{})
        z = self.fine.get("composition",{}).get("groups",{}).get(self.name,{}).get("layers",{})
        rows = [(styles.get(r,{}).get("z",z[r][2]*3 if r in z else i),r,label,visible(flags,r))
                for i,(r,label) in enumerate(LABELS.items(),1) if r!="sig"]
        rows += [(t["style"].get("z",3),i,LABELS[t["role"]]+f" 副本 {i+1}",not t.get("hidden"))
                 for i,t in enumerate(self.extra) if t["group"]==self.name]
        for _,key,label,on in sorted(rows,key=lambda r:-r[0]):
            item = QListWidgetItem(("● " if on else "○ ")+label,self.list)
            item.setData(KEY,key)
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
        self.list.setCurrentRow(0)

    def reorder(self,*_):
        styles = self.native.setdefault("groups",{}).setdefault(self.name,{})
        for i in range(self.list.count()):
            key = self.list.item(i).data(KEY)
            spec = self.extra[key]["style"] if isinstance(key,int) else styles.setdefault(key,{})
            spec["z"] = self.list.count()-i

    def duplicate(self):
        if len(self.extra)>=48:
            self.note.setText("每张图最多 48 个副本。")
            return
        key = self.list.currentItem().data(KEY)
        if isinstance(key,int):
            item = deepcopy(self.extra[key])
            item.pop("hidden",None)
            item.pop("uid",None)
        else:
            spec = self.native.get("groups",{}).get(self.name,{}).get(key,{})
            item = dict(group=self.name,role=key,style=deepcopy(spec))
            if key=="density":
                flags = self.fine.get("layers",{}).get(self.name,layers(self.panel.layers.obj,self.name))
                item["half"] = "half" in flags
        self.extra.append(item)
        self.refresh()
        index = next(i for i in range(self.list.count()) if self.list.item(i).data(KEY)==len(self.extra)-1)
        self.list.insertItem(0,self.list.takeItem(index))
        self.list.setCurrentRow(0)
        self.reorder()

    def remove(self):
        key = self.list.currentItem().data(KEY)
        if isinstance(key,int):
            self.extra.pop(key)
            self.refresh()
        else:
            self.note.setText("基础图层可在分组图层中关闭。")

    def borrow(self):
        uid,name = self.sources.currentData()
        draft = deepcopy(self.fine)
        try:
            transfer(draft,self.name,self.panel.doc.book.items[uid],name,
                     self.panel.fine.method in ("welch","oneway","welch_anova"))
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.fine = draft
        self.native = draft["native"]
        self.extra = self.native["extra"]
        self.refresh()

    def apply(self):
        if not self.extra:
            self.native.pop("extra",None)
        if not self.native:
            self.fine.pop("native",None)
        try:
            if self.fine!=self.panel.fine.data:
                publish(self.panel,self.fine)
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.accept()
