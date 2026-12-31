"""SVG-first portable layer inspector. Accept commits one undoable graph edit."""
from copy import deepcopy
from PySide6.QtWidgets import (QDialog,QFormLayout,QDialogButtonBox,QLineEdit,QComboBox,
                               QCheckBox,QDoubleSpinBox,QMessageBox,QPushButton,
                               QHBoxLayout,QFileDialog,QLabel)
from hybrid import validate,import_layer


def edit(panel,slot=0):
    layers = deepcopy(panel.fine.data.get("hybrid",[]))
    dialog = QDialog(panel)
    dialog.setWindowTitle("SVG 与自定义图层 · Hybrid Graph")
    form = QFormLayout(dialog)
    select = QComboBox()
    form.addRow("图层",select)
    tools = QHBoxLayout()
    add = QPushButton("导入 SVG / PNG…")
    vector = QPushButton("编辑 SVG 元素…")
    remove = QPushButton("移除图层")
    for button in (add,vector,remove):
        tools.addWidget(button)
    form.addRow(tools)
    show = QCheckBox("显示图层")
    form.addRow(show)
    color,text = QLineEdit(),QLineEdit()
    alpha,z = QDoubleSpinBox(),QDoubleSpinBox()
    alpha.setRange(0,1)
    alpha.setSingleStep(.05)
    z.setRange(-1000,1000)
    form.addRow("颜色 #RRGGBB",color)
    form.addRow("文字",text)
    form.addRow("不透明度",alpha)
    form.addRow("层次",z)
    bounds = []
    for label in ["左 X","右 X","下 Y","上 Y"]:
        spin = QDoubleSpinBox()
        spin.setRange(-1e9,1e9)
        spin.setDecimals(5)
        spin.setSingleStep(.05)
        form.addRow(label,spin)
        bounds.append(spin)
    tip = QLabel()
    form.addRow(tip)
    index = -1

    def store():
        if index<0:
            return
        item = layers[index]
        item.update(visible=show.isChecked(),alpha=alpha.value(),z=z.value())
        if color.isEnabled():
            item["color"] = color.text()
        if text.isEnabled():
            item["text"] = text.text()
        if item["kind"] in ("image","svg"):
            item["extent"] = [w.value() for w in bounds]

    def load(i):
        nonlocal index
        store()
        index = i
        item = layers[i] if i>=0 else {}
        kind = item.get("kind")
        for w in (show,alpha,z,remove):
            w.setEnabled(i>=0)
        show.setChecked(item.get("visible",True))
        alpha.setValue(item.get("alpha",1))
        z.setValue(item.get("z",20))
        color.setText(item.get("color","#204862"))
        color.setEnabled(kind not in (None,"image","svg"))
        text.setText(item.get("text",""))
        text.setEnabled(kind=="text")
        vector.setEnabled(kind=="svg")
        for spin,v in zip(bounds,item.get("extent",[0,1,0,1])):
            form.setRowVisible(spin,kind in ("image","svg"))
            spin.setValue(v)
        tip.setText(("相对坐标 0–1 · 保持长宽比" if item.get("space")=="axes" else "数据坐标")
                    if kind in ("image","svg") else "优先导入 SVG，PNG 仅作固定图片层。")

    def refresh(i):
        nonlocal index
        index = -1
        select.blockSignals(True)
        select.clear()
        for j,layer in enumerate(layers,1):
            select.addItem(f'{j} · {layer.get("name") or layer["kind"]}')
        select.setCurrentIndex(i)
        select.blockSignals(False)
        load(i)

    def add_file():
        path,_ = QFileDialog.getOpenFileName(dialog,"导入图层","","SVG 矢量图 (*.svg);;PNG 位图 (*.png)")
        if not path:
            return
        try:
            layer = import_layer(path)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(dialog,"无法导入",str(exc))
            return
        store()
        layers.append(layer)
        refresh(len(layers)-1)

    def drop():
        layers.pop(index)
        refresh(min(index,len(layers)-1))

    def modify():
        from svg_ui import VectorEditor
        try:
            store()
            editor = VectorEditor(dialog,layers[index])
            if editor.exec():
                layers[index] = editor.layer
        except ValueError as exc:
            QMessageBox.warning(dialog,"无法编辑",str(exc))

    select.currentIndexChanged.connect(load)
    add.clicked.connect(add_file)
    remove.clicked.connect(drop)
    vector.clicked.connect(modify)
    refresh(min(slot,len(layers)-1))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    form.addRow(buttons)
    buttons.rejected.connect(dialog.reject)
    buttons.accepted.connect(dialog.accept)
    while dialog.exec():
        store()
        try:
            validate(layers)
        except ValueError as exc:
            QMessageBox.warning(panel,"图层设置",str(exc))
            continue
        panel.fine.set_value("hybrid",layers or None)
        return
