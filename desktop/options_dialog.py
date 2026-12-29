from itertools import combinations
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox,QComboBox,QDialog,QFormLayout,QListWidget,
                               QListWidgetItem,QPushButton,QLabel,QSpinBox)
from model_options import levels,predictors


class Options(QDialog):
    def __init__(self,parent,table,method,names,config):
        super().__init__(parent)
        self.resize(470,480)
        self.setWindowTitle("Model options")
        form = QFormLayout(self)
        form.addRow(QLabel("分类变量选择参照水平。数值型类别也可手动指定。"))
        self.refs = {}
        self.method = method
        selected = predictors(method,names)
        for k in selected:
            box = self.refs[k] = QComboBox()
            box.addItem("Numeric",None)
            values = levels(table,k)
            if 2<=len(values)<=12:
                for value in values:
                    box.addItem("Reference · "+value,value)
            if k in config["references"]:
                box.setCurrentIndex(max(0,box.findData(config["references"][k])))
            form.addRow(k,box)
        self.interactions = QListWidget()
        form.addRow("Interactions",self.interactions)
        for pair in combinations(selected,2):
            item = QListWidgetItem(" × ".join(pair),self.interactions)
            item.setData(Qt.ItemDataRole.UserRole,list(pair))
            item.setCheckState(Qt.CheckState.Checked if list(pair) in config["interactions"] else Qt.CheckState.Unchecked)
        self.robust = QCheckBox("Robust SE · "+("HC3（仅均值区间）" if method=="ols" else "HC0"))
        self.robust.setChecked(config["robust"])
        if method!="cox":
            form.addRow(self.robust)
        else:
            self.robust.hide()
        if method=="logistic":
            self.folds = QComboBox()
            self.folds.addItem("In-sample · 拟合样本",0)
            for i in range(2,11):
                self.folds.addItem(f"Stratified {i}-fold",i)
            self.folds.setCurrentIndex(self.folds.findData(config.get("folds",0)))
            form.addRow("ROC / Calibration",self.folds)
            self.reps = QSpinBox()
            self.reps.setRange(200,5000)
            self.reps.setValue(config.get("reps",500))
            form.addRow("Bootstrap · 固定分数",self.reps)
            self.seed = QSpinBox()
            self.seed.setRange(0,2147483647)
            self.seed.setValue(config.get("seed",42))
            form.addRow("Random seed",self.seed)
        apply = QPushButton("应用选项")
        apply.clicked.connect(self.accept)
        form.addRow(apply)

    def config(self):
        validation = {}
        if self.method=="logistic":
            validation.update(folds=self.folds.currentData(),reps=self.reps.value(),seed=self.seed.value())
        return dict(**validation,references={k:b.currentData() for k,b in self.refs.items() if b.currentData() is not None},
                    interactions=[v.data(Qt.ItemDataRole.UserRole) for v in map(self.interactions.item,range(self.interactions.count()))
                                  if v.checkState()==Qt.CheckState.Checked],robust=self.robust.isChecked())
