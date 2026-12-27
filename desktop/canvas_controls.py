"""Style controls for observations and movable labels."""
from PySide6.QtWidgets import (QComboBox,QPushButton,QColorDialog,QSpinBox,
                               QWidget,QFormLayout,QHBoxLayout,QLabel)
from PySide6.QtGui import QColor
from canvas_spec import symbol_style

SHAPES = {"circle":"圆形","square":"方形","triangle":"三角形","diamond":"菱形","cross":"十字"}


class Symbols(QWidget):
    def __init__(self,fine):
        super().__init__()
        self.fine = fine
        self.busy = True
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.scope = QComboBox()
        self.scope.setMinimumContentsLength(6)
        self.scope.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scope.currentIndexChanged.connect(self.load)
        form.addRow("观测点",self.scope)
        self.shape = QComboBox()
        self.shape.addItem("自动",None)
        for key,title in SHAPES.items():
            self.shape.addItem(title,key)
        self.shape.currentIndexChanged.connect(lambda _:self.change("shape",self.shape.currentData()))
        form.addRow("形状",self.shape)
        self.colors = {}
        for key,label in (("fill","填充"),("edge","描边")):
            row = QHBoxLayout()
            button = self.colors[key] = QPushButton()
            button.clicked.connect(lambda _,k=key:self.pick(k))
            row.addWidget(button)
            for title,value in (("无","none"),("自动",None)):
                btn = QPushButton(title)
                btn.clicked.connect(lambda _,k=key,v=value:self.change(k,v))
                row.addWidget(btn)
            form.addRow(label,row)
        self.spins = {}
        for key,title,minimum,maximum in (("width","边宽 ×0.1 pt",-1,40),("alpha","不透明度 %",4,100)):
            spin = self.spins[key] = QSpinBox()
            spin.setRange(minimum,maximum)
            spin.setSpecialValueText("自动")
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda v,k=key,m=minimum:self.change(k,None if v==m else v))
            form.addRow(title,spin)
        reset = QPushButton("清除此范围的点样式")
        reset.clicked.connect(lambda:self.change(None,None))
        form.addRow(reset)

    def bind(self,names):
        name = self.scope.currentData()
        self.busy = True
        self.scope.clear()
        self.scope.addItem("全部组","")
        for n in names:
            self.scope.addItem(n,n)
        self.scope.setCurrentIndex(max(0,self.scope.findData(name)))
        self.busy = False
        self.load()

    def load(self,*_):
        if self.busy:
            return
        self.busy = True
        style = symbol_style(self.fine.data,self.scope.currentData() or "")
        self.shape.setCurrentIndex(max(0,self.shape.findData(style.get("shape"))))
        for k,btn in self.colors.items():
            c = style.get(k)
            btn.setText("无" if c=="none" else c or "选色")
            btn.setStyleSheet(f"border-bottom:4px solid {c};" if c and c!="none" else "")
        for k,w in self.spins.items():
            w.setValue(style.get(k,w.minimum()))
        self.busy = False

    def pick(self,key):
        initial = QColor(self.colors[key].text())
        c = QColorDialog.getColor(initial if initial.isValid() else QColor("#0072b2"),self,"选择观测点颜色")
        if c.isValid():
            self.change(key,c.name())

    def change(self,key,value):
        if self.busy:
            return
        name = self.scope.currentData() or ""
        styles = self.fine.data.get("symbols",{}).copy()
        style = styles.pop(name,{}).copy() if key else {}
        if not key:
            styles.pop(name,None)
        elif value is None:
            style.pop(key,None)
        else:
            style[key] = value
        if style:
            styles[name] = style
        self.fine.set_value("symbols",styles,(name,key) if key in self.spins else None)
        self.load()


class Positions(QWidget):
    def __init__(self,fine):
        super().__init__()
        self.fine = fine
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.target = QComboBox()
        self.target.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.target.setMinimumContentsLength(8)
        form.addRow("对象",self.target)
        tip = QLabel("拖动文字或括号改变位置，按 Esc 取消。")
        tip.setWordWrap(True)
        form.addRow(tip)
        for label,all_items in (("还原选中位置",False),("还原全部位置",True)):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _,a=all_items:self.reset(a))
            form.addRow(btn)

    def bind(self,plot,selected=None):
        current = selected or self.target.currentData()
        self.target.clear()
        labels = {key:label for kind,key,rect,label in plot.hits if kind in ("text","sig","title")}
        for key in self.fine.data.get("moves",{}):
            labels.setdefault(key,key)
        for key,label in labels.items():
            self.target.addItem(label,key)
        self.target.setCurrentIndex(max(0,self.target.findData(current)))

    def reset(self,all_items):
        moves = self.fine.data.get("moves",{}).copy()
        if not all_items and self.target.currentData() not in moves:
            return
        moves.pop(self.target.currentData(),None)
        self.fine.set_value("moves",{} if all_items else moves)
