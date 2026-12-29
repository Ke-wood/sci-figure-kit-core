"""Assign named Matrix columns. Store names so reordering columns cannot swap roles."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QFormLayout,QComboBox,QListWidget,QListWidgetItem,QPushButton,QMessageBox

ROLES = {
    "km":("Time","Event · 0/1","Group · optional"),
    "cox":("Time","Event · 0/1","Predictors"),
    "roc":("Truth · 0/1","Score","Other scores"),
    "ols":("Outcome","Main predictor","Covariates"),
    "logistic":("Outcome · 0/1","Main predictor","Covariates"),
    "partial":("Y","X","Controls"),
}


class Fields(QDialog):
    def __init__(self,parent,method,names,previous):
        super().__init__(parent)
        self.setWindowTitle("Model variables")
        self.resize(445,365)
        form = QFormLayout(self)
        first,second,other = ROLES[method]
        self.one,self.two = QComboBox(),QComboBox()
        for i,(title,combo) in enumerate(((first,self.one),(second,self.two))):
            combo.addItems(names)
            combo.setCurrentIndex(names.index(previous[i]) if previous and previous[i] in names else i)
            form.addRow(title,combo)
        self.extra = QListWidget()
        form.addRow(other,self.extra)
        for name in names:
            item = QListWidgetItem(name,self.extra)
            item.setCheckState(Qt.CheckState.Checked if previous and name in previous[2:] else Qt.CheckState.Unchecked)
        for combo in (self.one,self.two):
            combo.currentTextChanged.connect(self.sync)
        self.sync()
        button = QPushButton("应用变量")
        form.addRow(button)
        button.clicked.connect(self.accept)

    def sync(self):
        for i in range(self.extra.count()):
            item = self.extra.item(i)
            item.setHidden(item.text() in (self.one.currentText(),self.two.currentText()))

    def accept(self):
        self.columns = [self.one.currentText(),self.two.currentText()]
        if len(set(self.columns))<2:
            QMessageBox.warning(self,"变量","请为两个角色选择不同变量")
            return
        self.columns.extend(item.text() for item in map(self.extra.item,range(self.extra.count()))
                            if not item.isHidden() and item.checkState()==Qt.CheckState.Checked)
        super().accept()
