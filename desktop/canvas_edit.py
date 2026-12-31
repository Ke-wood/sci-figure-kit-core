"""Inline editing and a single undo record for batch text changes."""
from copy import deepcopy
import re
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QFormLayout,QSpinBox,QComboBox,
                               QPushButton,QColorDialog,QLineEdit)
from canvas_format import validate_labels


def apply_labels(page,keys,changes):
    panel = page.panel
    labels = deepcopy(panel.fine.data.get("labels",{}))
    for key in keys:
        if changes:
            labels.setdefault(key,{}).update(changes)
        else:
            labels.pop(key,None)
    try:
        validate_labels(labels)
    except ValueError as exc:
        panel.note.setText(str(exc))
        return
    panel.fine.set_value("labels",labels)


class Inline(QLineEdit):
    def __init__(self,page,item):
        super().__init__(page)
        self.page = page
        self.key = item[1]
        title = self.key=="title"
        self.setMaxLength(64 if title else 100)
        self.setText(page.panel.title.text() if title else item[3])
        self.original = self.text()
        box = page.box(item)
        w = min(page.width(),max(210,int(box.width()+36)))
        self.setGeometry(max(0,min(page.width()-w,int(box.center().x()-w/2))),
                         max(0,min(page.height()-32,int(box.center().y()-16))),w,32)
        self.setPlaceholderText("图标题 · Enter 确认")
        self.returnPressed.connect(self.submit)
        self.show()
        self.setFocus()
        self.selectAll()

    def submit(self):
        page = self.page
        value = self.text().strip()
        self.close_editor()
        if not page.active() or value==self.original or not value.isprintable():
            return
        if self.key=="title":
            page.panel.title.setText(value)
        elif value:
            apply_labels(page,[self.key],{"text":value})

    def close_editor(self):
        if self.page.editor is self:
            self.page.editor = None
            self.hide()
            self.deleteLater()

    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.close_editor()

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:
            self.close_editor()
        else:
            super().keyPressEvent(event)


def editable(item):
    kind,key,_,label = item
    if kind!="title" and (kind!="text" or not re.fullmatch(r"\d+:(x|y|heading|left|right)",key)
            or not label.isprintable() or len(label)>100 or
            re.search(r"(?i)\b(?:p|q|r|F|n|AUC|SE|CI|SD|SEM|FDR|HR|OR)\s*[=<>≤≥]|%\s*CI|±",label)):
        return False
    return True


def edit(page,item):
    if not editable(item):
        return
    if page.editor:
        page.editor.close_editor()
    page.editor = Inline(page,item)


def formatting(page,keys):
    dlg = QDialog(page)
    dlg.setWindowTitle(f"编辑 {len(keys)} 个元素")
    form = QFormLayout(dlg)
    opts = {}
    for key,label,low,high in (("size","字号 pt",6,32),("rotation","角度 °",-90,90)):
        spin = opts[key] = QSpinBox()
        spin.setRange(low-1,high)
        spin.setValue(low-1)
        spin.setSpecialValueText("保持")
        form.addRow(label,spin)
    bold = QComboBox()
    bold.addItems(["保持","常规","加粗"])
    form.addRow("字重",bold)
    color = QPushButton("保持")
    def choose():
        value = QColorDialog.getColor(parent=dlg)
        if value.isValid():
            color.setText(value.name())
    color.clicked.connect(choose)
    form.addRow("文字颜色",color)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dlg.accept)
    buttons.rejected.connect(dlg.reject)
    form.addRow(buttons)
    if dlg.exec() and page.active():
        changes = {k:v.value() for k,v in opts.items() if v.value()!=v.minimum()}
        if bold.currentIndex():
            changes["bold"] = bold.currentIndex()==2
        if color.text().startswith("#"):
            changes["color"] = color.text()
        if changes:
            apply_labels(page,keys,changes)
