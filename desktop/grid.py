import csv
import io
import math
import statistics
import excel_block
from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QComboBox, QFormLayout, QInputDialog,
    QLabel, QLineEdit, QMenu, QMessageBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QCheckBox, QVBoxLayout, QTableWidgetSelectionRange,
)
from sheet_formats import row_limit, FORMATS, WIDE, check_grid, headers, layout, observations


def parse_block(text,delimiter="\t"):
    if len(text)>16*1024*1024:
        raise ValueError("剪贴板数据超过 16 MiB")
    block = []
    for row in csv.reader(io.StringIO(text.lstrip("\ufeff")),delimiter=delimiter,strict=True):
        if len(row)>64 or len(block)>=30001:
            raise ValueError("最多 30000 行数据、64 列")
        block.append(row)
    return block


class PastePreview(QDialog):
    def __init__(self, grid, text):
        super().__init__(grid)
        self.resize(650,440)
        self.setWindowTitle("粘贴预览")
        self.grid, self.text = grid,text
        self.original = grid.state
        body = QVBoxLayout(self)
        self.separator = QComboBox()
        self.separator.addItems(["Tab · Excel / WPS","Comma · CSV","Semicolon"])
        self.separator.setCurrentIndex(excel_block.delimiter(text))
        body.addWidget(self.separator)
        self.replace = QCheckBox("首行为列名，替换整个表（可撤销）")
        body.addWidget(self.replace)
        self.multi = QCheckBox("Excel 多级表头 · 组名和 R 子列，转换为原表行（替换整表）")
        self.multi.setVisible(grid.kind in ("Column","Grouped"))
        body.addWidget(self.multi)
        self.view = QTableWidget()
        self.view.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        body.addWidget(self.view)
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        body.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText("应用粘贴")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        body.addWidget(buttons)
        self.replace.toggled.connect(self.refresh)
        self.multi.toggled.connect(self.mode)
        self.separator.currentIndexChanged.connect(self.detect)
        self.detect()

    def mode(self):
        self.replace.setEnabled(not self.multi.isChecked())
        self.refresh()

    def detect(self):
        try:
            block = parse_block(self.text,["\t",",",";"][self.separator.currentIndex()])
            mode = excel_block.suggest(self.grid.kind,block,self.original[0])
        except (ValueError,csv.Error):
            mode = ""
        self.multi.setChecked(mode=="replicates")
        self.replace.setChecked(mode=="header")
        self.refresh()

    def refresh(self):
        self.ok.setEnabled(False)
        self.view.clear()
        self.view.setRowCount(0)
        try:
            block = parse_block(self.text,["\t",",",";"][self.separator.currentIndex()])
            if self.multi.isChecked():
                self.candidate = excel_block.expand(self.grid.kind,block,self.original[0][0])
            else:
                self.candidate = self.grid.pasted(block,self.replace.isChecked())
            cols,rows = self.candidate
            check_grid(dict(layout=self.grid.kind,headers=cols,rows=rows))
            start = 0 if self.replace.isChecked() or self.multi.isChecked() else max(self.grid.currentRow(),0)
            preview = rows[start:start+20]
            self.view.setColumnCount(len(cols))
            self.view.setHorizontalHeaderLabels(cols)
            self.view.setRowCount(len(preview))
            self.view.setVerticalHeaderLabels([str(start+i+1) for i in range(len(preview))])
            for i,row in enumerate(preview):
                for j,value in enumerate(row):
                    self.view.setItem(i,j,QTableWidgetItem(value))
            self.note.setText(f"应用后共 {len(rows)} 行 × {len(cols)} 列，预览从第 {start+1} 行起最多 20 行。")
            self.ok.setEnabled(True)
            try:
                observations(dict(layout=self.grid.kind,headers=cols,rows=rows))
            except ValueError as exc:
                self.note.setText(self.note.text()+"\n可继续录入，分析前需检查："+str(exc))
        except (ValueError,csv.Error) as exc:
            self.note.setText(str(exc))


class NewSheet(QDialog):
    def __init__(self, parent, name):
        super().__init__(parent)
        self.setWindowTitle("新建数据表")
        form = QFormLayout(self)
        self.name = QLineEdit(name)
        self.kind = QComboBox()
        self.kind.addItems(FORMATS.keys())
        form.addRow("表名", self.name)
        form.addRow("数据结构", self.kind)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setMinimumWidth(360)
        form.addRow(self.hint)
        self.kind.currentTextChanged.connect(self.describe)
        self.kind.setCurrentText("Column")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def describe(self, kind):
        cols, hint = FORMATS[kind]
        self.hint.setText(hint+"\n\n"+"   |   ".join(cols)+"\n\n双击列头重命名。右键可含表头粘贴。")


class Grid(QTableWidget):
    edited = Signal()

    def __init__(self, obj):
        super().__init__()
        self.kind = layout(obj)
        self.downstream = lambda:[]
        self.inline = None
        self.setObjectName("dataGrid")
        self.setAlternatingRowColors(True)
        header = self.horizontalHeader()
        header.setDefaultSectionSize(144)
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self.header_menu)
        self.past, self.future = [], []
        self.state = (headers(obj),obj["rows"])
        self.render()
        self.itemChanged.connect(self.cell)
        self.horizontalHeader().sectionDoubleClicked.connect(self.rename)
        self.setSelectionMode(QTableWidget.SelectionMode.ContiguousSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)

    def surface(self):
        return self.inline if self.inline is not None and not self.inline.isHidden() else self

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,"inline",None) is not None:
            self.inline.setGeometry(self.rect())

    def toggle_inline(self):
        if self.surface() is self:
            from inline_groups import Inline
            if self.inline is None:
                self.inline = Inline(self)
                self.inline.hide()
            self.inline.sync()
            self.inline.setGeometry(self.rect())
            self.inline.show()
            self.inline.raise_()
            self.inline.setFocus()
            self.setFocusProxy(self.inline)
        else:
            self.setFocusProxy(None)
            self.inline.hide()
            self.setFocus()
        self.itemSelectionChanged.emit()

    def render(self):
        cols, rows = self.state
        i,j = max(0,self.currentRow()), max(0,self.currentColumn())
        with QSignalBlocker(self):
            self.clearContents()
            self.setColumnCount(len(cols))
            self.setRowCount(len(rows))
            self.setHorizontalHeaderLabels(cols)
            self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            for y,row in enumerate(rows):
                for x,v in enumerate(row):
                    if v or len(rows)*len(cols)<=1000:
                        self.setItem(y,x,QTableWidgetItem(v))
            self.setCurrentCell(min(i,len(rows)-1),min(j,len(cols)-1))
        if self.surface() is not self:
            try:
                self.inline.sync()
                self.inline.raise_()
            except ValueError:
                self.toggle_inline()

    def commit(self, cols, rows, redraw=True):
        if (cols,rows) == self.state:
            return
        check_grid(dict(layout=self.kind,headers=cols,rows=rows))
        self.past = self.past[-49:] + [self.state]
        self.future.clear()
        self.state = cols,rows
        if redraw:
            self.render()
        elif self.surface() is not self:
            self.inline.sync()
        self.edited.emit()

    def cell(self,item):
        cols, rows = self.state
        new = rows.copy()
        i = item.row()
        new[i] = rows[i].copy()
        new[i][item.column()] = item.text()
        self.commit(cols,new,False)

    def step(self,redo=False):
        source,dest = (self.future,self.past) if redo else (self.past,self.future)
        if source:
            dest.append(self.state)
            self.state = source.pop()
            self.render()
            self.edited.emit()

    def rename(self,j):
        cols,rows = self.state
        value,ok = QInputDialog.getText(self,"修改列名","列名",text=cols[j])
        if ok:
            new = cols.copy()
            new[j] = value.strip()
            self.safe(lambda: self.commit(new,rows))

    def paste_text(self,text,with_header=False):
        if text:
            self.commit(*self.pasted(parse_block(text),with_header))

    def pasted(self,block,with_header):
        if not block:
            raise ValueError("剪贴板没有数据")
        cols,rows = self.state
        if with_header:
            cols = [v.strip() for v in block[0]]
            block = block[1:]
            if not block or any(len(r)!=len(cols) for r in block):
                raise ValueError("需要表头及等宽数据行")
            return cols,block
        i,j = max(0,self.currentRow()),max(0,self.currentColumn())
        width = max(map(len,block))
        if not width or any(r and len(r)!=width for r in block):
            raise ValueError("粘贴区域各行列数不一致，请检查分隔符")
        ncol = max(len(cols),j+width)
        if ncol>64 or (self.kind not in WIDE and ncol>len(cols)) or i+len(block)>row_limit(self.kind):
            raise ValueError("超出当前表格允许的行列数")
        cols = self.extend(cols,ncol)
        new = [r+[""]*(ncol-len(r)) for r in rows]
        new.extend([[""]*ncol for _ in range(i+len(block)-len(rows))])
        for k,row in enumerate(block,i):
            new[k][j:j+width] = row+[""]*(width-len(row))
        return cols,new

    def smart_paste(self):
        text = QApplication.clipboard().text()
        sep = excel_block.delimiter(text)
        if "\n" in text and (sep or excel_block.suggest(self.kind,parse_block(text),self.state[0])):
            self.preview_paste()
        else:
            self.paste_text(text)

    def preview_paste(self):
        dlg = PastePreview(self,QApplication.clipboard().text())
        try:
            if not dlg.exec() or not dlg.ok.isEnabled():
                return
            if (dlg.multi.isChecked() or dlg.replace.isChecked()) and any(any(r) for r in self.state[1]):
                if QMessageBox.question(self,"替换整表",f"当前数据及列名将被替换，关联 {len(self.downstream())} 个对象。继续？",
                        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                    return
            if self.state is not dlg.original:
                raise ValueError("原表已变化，请重新粘贴")
            self.commit(*dlg.candidate)
        finally:
            dlg.deleteLater()

    def fill(self,direction):
        selected = self.selectedRanges()
        if not selected:
            return
        r = selected[0]
        cols,rows = self.state
        new = rows.copy()
        for i in range(r.topRow(),r.bottomRow()+1):
            new[i] = rows[i].copy()
            for j in range(r.leftColumn(),r.rightColumn()+1):
                new[i][j] = rows[r.topRow()][j] if direction=="down" else rows[i][r.leftColumn()]
        self.commit(cols,new)
        self.setRangeSelected(r,True)

    def summary(self):
        view = self.surface()
        selected = view.selectedRanges()
        if not selected:
            return ""
        r = selected[0]
        cols,rows = self.state
        count = r.rowCount()*r.columnCount()
        if count>10000:
            return f"已选 {count} 格"
        values = []
        for i in range(r.topRow(),r.bottomRow()+1):
            for j in range(r.leftColumn(),r.rightColumn()+1):
                cell = view.item(i,j)
                v = cell.text() if cell else ""
                try:
                    number = float(v)
                    if math.isfinite(number) and abs(number)<=1e100:
                        values.append(number)
                except ValueError:
                    pass
        detail = f"已选 {count} 格 · 数值 {len(values)}"
        if values:
            detail += f"\nMean  {statistics.mean(values):.6g}"
        if len(values)>1:
            detail += f"    SD  {statistics.stdev(values):.6g}"
        return detail

    @staticmethod
    def extend(cols,size):
        result = cols.copy()
        i = 1
        while len(result)<size:
            if f"group {i}" not in [c.casefold() for c in result]:
                result.append(f"Group {i}")
            i += 1
        return result

    def selection(self,clear=False):
        ranges = self.selectedRanges()
        if not ranges:
            return
        r = ranges[0]
        cols,rows = self.state
        new = rows.copy()
        out = io.StringIO()
        writer = csv.writer(out,delimiter="\t",lineterminator="\n")
        for i in range(r.topRow(),r.bottomRow()+1):
            cells = rows[i][r.leftColumn():r.rightColumn()+1]
            if clear:
                new[i] = rows[i].copy()
                new[i][r.leftColumn():r.rightColumn()+1] = [""]*len(cells)
            else:
                writer.writerow(cells)
        if clear:
            self.commit(cols,new)
        else:
            QApplication.clipboard().setText(out.getvalue())

    def resize_grid(self,op):
        cols,rows = self.state
        selected = self.selectedRanges()
        r = selected[0] if selected else QTableWidgetSelectionRange(0,0,0,0)
        i,j = r.topRow(),r.leftColumn()
        if op == "insert":
            self.commit(cols,rows[:i]+[[""]*len(cols) for _ in range(r.rowCount())]+rows[i:])
        elif op == "append":
            self.commit(cols,rows+[[""]*len(cols)])
        elif op == "drop":
            self.commit(cols,rows[:i]+rows[r.bottomRow()+1:])
        elif op == "add":
            self.commit(self.extend(cols,len(cols)+1),[r+[""] for r in rows])
        elif op in ("remove","insert_col"):
            if (self.kind=="GroupedMatrix" and j<2) or (j==0 and self.kind in ("Grouped","Matrix")):
                raise ValueError("请保留首列标签")
            if op=="remove":
                k = r.rightColumn()+1
                self.commit(cols[:j]+cols[k:],[row[:j]+row[k:] for row in rows])
            else:
                extra = self.extend(cols,len(cols)+r.columnCount())[len(cols):]
                self.commit(cols[:j]+extra+cols[j:],[row[:j]+[""]*len(extra)+row[j:] for row in rows])

    def paste_all(self):
        if any(v for row in self.state[1] for v in row):
            if QMessageBox.question(self,"替换数据","用剪贴板内容替换整个表及列名？可撤销。",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        self.paste_text(QApplication.clipboard().text(),True)

    def safe(self,fn):
        try:
            fn()
        except (ValueError,csv.Error) as exc:
            QMessageBox.warning(self,"表格未更改",str(exc))

    def cleanup(self):
        from clean_dialog import Cleanup
        dialog = Cleanup(self)
        dialog.exec()
        dialog.deleteLater()

    def replicates_dialog(self):
        from replicates import Replicates
        dialog = Replicates(self)
        dialog.exec()
        dialog.deleteLater()

    def columns_dialog(self):
        from column_manager import Columns
        dialog = Columns(self)
        dialog.exec()
        dialog.deleteLater()

    def header_menu(self,pos):
        header = self.horizontalHeader()
        j = header.logicalIndexAt(pos)
        if j<0:
            return
        self.selectColumn(j)
        menu = QMenu(self)
        menu.addAction("修改列名",lambda:self.rename(j))
        if self.kind in ("Column","Grouped"):
            menu.addAction("分组与重复…",lambda:self.safe(self.replicates_dialog))
        menu.addAction("列管理…",self.columns_dialog)
        menu.exec(header.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def menu(self,pos):
        from inline_groups import batch
        menu = QMenu(self)
        menu.addAction("填充选区…",lambda:self.safe(lambda:batch(self,"value")))
        menu.addAction("清洗选区…",lambda:self.safe(self.cleanup))
        menu.addAction("列管理…",self.columns_dialog)
        for label, fn in [("撤销  Ctrl+Z", self.step),("重做  Ctrl+Y",lambda:self.step(True)),
                          ("复制  Ctrl+C", self.selection),("粘贴  Ctrl+V",self.smart_paste),
                          ("含表头粘贴并替换整表",self.paste_all),("清空选区",lambda:self.selection(True)),
                          ("粘贴预览  Ctrl+Shift+V",self.preview_paste),
                          ("向下填充  Ctrl+D",lambda:self.fill("down")),
                          ("向右填充  Ctrl+R",lambda:self.fill("right")),
                          ("按选区插入行",lambda:self.resize_grid("insert")),("追加行",lambda:self.resize_grid("append")),
                          ("移除选中行",lambda:self.resize_grid("drop"))]:
            menu.addAction(label, lambda checked=False,f=fn:self.safe(f))
        if self.kind in WIDE:
            menu.addAction("追加列",lambda:self.safe(lambda:self.resize_grid("add")))
            menu.addAction("按选区插入列",lambda:self.safe(lambda:self.resize_grid("insert_col")))
            menu.addAction("移除选中列",lambda:self.safe(lambda:self.resize_grid("remove")))
        menu.exec(self.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def keyPressEvent(self,event):
        ctrl = Qt.KeyboardModifier.ControlModifier
        shift = Qt.KeyboardModifier.ShiftModifier
        if event.modifiers()==ctrl and event.key() in (Qt.Key.Key_D,Qt.Key.Key_R):
            self.fill("down" if event.key()==Qt.Key.Key_D else "right")
            return
        if event.modifiers()==(ctrl|shift) and event.key()==Qt.Key.Key_V:
            self.safe(self.preview_paste)
            return
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and event.modifiers() in (Qt.KeyboardModifier.NoModifier,shift):
            i = self.currentRow()+(-1 if event.modifiers()==shift else 1)
            if i==self.rowCount() and i<row_limit(self.kind):
                self.resize_grid("append")
            self.setCurrentCell(max(0,min(self.rowCount()-1,i)),self.currentColumn())
            return
        key = QKeySequence.StandardKey
        for shortcut,fn in [(key.Undo,self.step),(key.Redo,lambda:self.step(True)),
                            (key.Copy,self.selection),(key.Paste,self.smart_paste),
                            (key.Delete,lambda:self.selection(True))]:
            if event.matches(shortcut):
                self.safe(fn)
                return
        super().keyPressEvent(event)
