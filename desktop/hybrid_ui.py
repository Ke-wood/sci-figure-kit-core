"""Data-only custom layer inspector. Edits use ordinary graph undo."""
from copy import deepcopy
from PySide6.QtWidgets import (QDialog,QFormLayout,QDialogButtonBox,QLineEdit,QComboBox,
                               QCheckBox,QDoubleSpinBox,QSpinBox,QMessageBox)
from hybrid import validate


def edit(panel):
    layers = deepcopy(panel.fine.data.get("hybrid",[]))
    if not layers:
        return
    dialog = QDialog(panel)
    dialog.setWindowTitle("Hybrid Graph · 自定义图层")
    form = QFormLayout(dialog)
    select = QComboBox()
    for i,layer in enumerate(layers,1):
        select.addItem(f'{i} · {layer.get("name") or layer["kind"]}')
    form.addRow("图层",select)
    show = QCheckBox("显示图层")
    form.addRow(show)
    color = QLineEdit()
    text = QLineEdit()
    alpha,z = QDoubleSpinBox(),QSpinBox()
    alpha.setRange(0,1)
    alpha.setSingleStep(.05)
    z.setRange(-1000,1000)
    form.addRow("颜色 #RRGGBB",color)
    form.addRow("文字",text)
    form.addRow("不透明度",alpha)
    form.addRow("层次",z)
    def load(i):
        item = layers[i]
        show.setChecked(item.get("visible",True))
        alpha.setValue(item.get("alpha",1))
        z.setValue(item.get("z",20))
        color.setText(item.get("color","#204862"))
        color.setEnabled(item["kind"]!="image")
        text.setText(item.get("text",""))
        text.setEnabled(item["kind"]=="text")
    select.currentIndexChanged.connect(load)
    load(0)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    form.addRow(buttons)
    buttons.rejected.connect(dialog.reject)
    buttons.accepted.connect(dialog.accept)
    while dialog.exec():
        item = layers[select.currentIndex()]
        item.update(visible=show.isChecked(),alpha=alpha.value(),z=z.value())
        if color.isEnabled():
            item["color"] = color.text()
        if text.isEnabled():
            item["text"] = text.text()
        try:
            validate(layers)
        except ValueError as exc:
            QMessageBox.warning(panel,"图层设置",str(exc))
            layers = deepcopy(panel.fine.data["hybrid"])
            continue
        panel.fine.set_value("hybrid",layers)
        return
