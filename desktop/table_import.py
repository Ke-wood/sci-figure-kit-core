"""Import an independent, editable table before numeric validation and cleanup."""
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QDialogButtonBox,QLineEdit,
    QComboBox,QLabel,QTableWidget,QTableWidgetItem,QFileDialog,QMessageBox)
from projects import Conflict
from contrast_manager import unique
from external_reader import read_grid,sheets,stamp
from sheet_formats import FORMATS,observations


class ImportTable(QDialog):
    def __init__(self,host,path):
        super().__init__(host)
        self.doc = host.active
        self.path = Path(path)
        self.setWindowTitle("导入独立数据表 · "+self.path.name)
        self.resize(675,500)
        box = QVBoxLayout(self)
        form = QFormLayout()
        box.addLayout(form)
        self.sheet = QComboBox()
        self.excel = self.path.suffix.lower()==".xlsx"
        if self.excel:
            self.sheet.addItems(sheets(self.path))
            form.addRow("工作表",self.sheet)
        else:
            self.sheet.hide()
        self.kind = QComboBox()
        self.kind.addItems(list(FORMATS))
        form.addRow("表格类型",self.kind)
        self.name = QLineEdit(unique({o["name"].casefold() for o in self.doc.book.items.values()},self.path.stem))
        self.name.setMaxLength(80)
        form.addRow("名称",self.name)
        self.target = QComboBox()
        self.target.addItems(["添加到当前项目","创建新项目"])
        self.target.setCurrentIndex(0 if self.doc.folder else 1)
        form.addRow("导入到",self.target)
        self.grid = QTableWidget()
        self.grid.setEditTriggers(self.grid.EditTrigger.NoEditTriggers)
        box.addWidget(self.grid)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        box.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText("导入副本")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.sheet.currentIndexChanged.connect(self.preview)
        self.kind.currentIndexChanged.connect(self.preview)
        self.preview()

    def preview(self):
        self.ok.setEnabled(False)
        self.grid.clear()
        self.grid.setRowCount(0)
        self.grid.setColumnCount(0)
        try:
            self.version = stamp(self.path)
            kind = self.kind.currentText()
            if self.excel and not self.sheet.currentText():
                raise ValueError("请选择普通工作表")
            cols,rows = read_grid(self.path,kind,self.sheet.currentText(),
                delimiter="\t" if self.path.suffix.lower()==".tsv" else ",")
            if stamp(self.path)!=self.version:
                raise ValueError("文件已变化，请重新预览")
            self.table = dict(kind="table",layout=kind,headers=cols,rows=rows,id=str(uuid4()))
            self.grid.setColumnCount(len(cols))
            self.grid.setHorizontalHeaderLabels(cols)
            self.grid.setRowCount(min(100,len(rows)))
            for i,row in enumerate(rows[:100]):
                for j,value in enumerate(row):
                    cell = QTableWidgetItem(value)
                    cell.setToolTip(repr(value))
                    self.grid.setItem(i,j,cell)
            note = f"首行为列名 · {len(rows)} 行 × {len(cols)} 列 · 最多预览 100 行。保留原值，不更新来源文件。"
            if kind!="SampleInfo":
                try:
                    observations(self.table)
                except ValueError as exc:
                    note += "\n待清洗 · "+str(exc)+"。导入后选择区域 → 清洗选区，再运行分析。"
            self.note.setText(note)
            self.ok.setEnabled(True)
        except Exception as exc:
            self.note.setText("无法读取 · "+str(exc))

    def accept(self):
        if not self.ok.isEnabled():
            return
        host = self.parent()
        try:
            table = dict(self.table,name=self.name.text().strip())
            folder = host.choose(True) if self.target.currentIndex() else None
            if self.target.currentIndex() and not folder:
                return
            if stamp(self.path)!=self.version:
                self.preview()
                self.note.setText("文件已变化，请重新核对。\n"+self.note.text())
                return
            if folder:
                host.new_path(folder,dict(objects=[table],draft=""))
            else:
                doc = self.doc
                if host.active is not doc:
                    raise ValueError("当前项目已切换，请重新导入")
                uid = doc.book.put(table)
                doc.make_page(uid)
                doc.mark()
                doc.redraw([uid])
                with QSignalBlocker(doc.tabs):
                    doc.tabs.setCurrentWidget(doc.pages[uid])
                doc.refresh()
                doc.structure.emit()
            super().accept()
        except (OSError,ValueError,Conflict) as exc:
            self.note.setText(str(exc))


def choose_table(host):
    path,_ = QFileDialog.getOpenFileName(host,"导入独立数据表","","Excel / CSV / TSV (*.xlsx *.csv *.tsv)")
    if path:
        try:
            dialog = ImportTable(host,path)
        except Exception as exc:
            QMessageBox.warning(host,"未导入",str(exc))
            return
        dialog.exec()
        dialog.deleteLater()
