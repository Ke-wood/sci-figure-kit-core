"""Read-only result and candidate viewer. No fitting or source edits."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QLabel,QVBoxLayout,QComboBox,QTableView,
    QSplitter,QSizePolicy)
from analyze import FeatureModel


def descriptive_tables(groups,error):
    if error=="IQR":
        rows = [["Group","n","Median","Q1","Q3"]]
        rows.extend([name,len(values),center,*spread] for name,values,center,spread in groups)
    else:
        rows = [["Group","n","Mean",error]]
        rows.extend([name,len(values),center,spread] for name,values,center,spread in groups)
    return {"Summary":rows}


class Image(QLabel):
    def __init__(self):
        super().__init__("选择右侧图型查看")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background:white;border:1px solid #dae4eb")
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.setMinimumSize(120,105)
        self.source = None

    def display(self,pix):
        self.source = pix
        if pix is None:
            self.setText("选择右侧图型查看")
        else:
            self.setPixmap(pix.scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,
                                      Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.source is not None:
            self.display(self.source)


class Results(QSplitter):
    def __init__(self,tables,caption):
        super().__init__(Qt.Orientation.Vertical)
        self.setChildrenCollapsible(False)
        self.setMinimumWidth(250)
        self.tables = tables
        top = QWidget()
        box = QVBoxLayout(top)
        box.setContentsMargins(0,0,5,2)
        self.caption = QLabel(caption)
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setWordWrap(True)
        self.caption.setStyleSheet("font-weight:600;color:#126a64;padding:4px")
        box.addWidget(self.caption)
        self.choice = QComboBox()
        self.choice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for key,rows in tables.items():
            if rows and rows[0]:
                self.choice.addItem(f"{key}    ·    {len(rows)-1} 行",key)
        box.addWidget(self.choice)
        self.table = QTableView()
        self.table.setAlternatingRowColors(True)
        self.table.setObjectName("previewResults")
        self.table.setStyleSheet("QTableView{background:white;alternate-background-color:#f4f8fa;gridline-color:#dbe5ec}")
        self.table.setMinimumHeight(70)
        self.table.horizontalHeader().setResizeContentsPrecision(50)
        box.addWidget(self.table)
        self.choice.currentIndexChanged.connect(self.show_table)
        self.show_table()
        self.addWidget(top)
        bottom = QWidget()
        box = QVBoxLayout(bottom)
        box.setContentsMargins(0,2,5,0)
        self.title = QLabel("图形预览")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        box.addWidget(self.title)
        self.preview = Image()
        box.addWidget(self.preview,1)
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        self.addWidget(bottom)
        self.setSizes([230,340])

    def show_table(self,*_):
        key = self.choice.currentData()
        if key is None:
            self.choice.setPlaceholderText("无独立结果表")
            return
        old = self.table.model()
        self.table.setModel(FeatureModel(self.tables[key],self.table))
        if old:
            old.deleteLater()
        self.table.resizeColumnsToContents()
        for i in range(self.table.model().columnCount()):
            self.table.setColumnWidth(i,min(230,max(58,self.table.columnWidth(i)+12)))

    def select(self,name,pix,hints):
        self.title.setText(name or "图形预览")
        self.preview.display(pix)
        self.note.setText(str(hints[0])[:100] if hints else "")
        self.note.setToolTip("\n".join(map(str,hints)))
