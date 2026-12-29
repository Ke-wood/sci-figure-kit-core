"""Edit categorical series and all six layer transforms in one undo operation."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,
    QHeaderView,QPushButton,QLabel,QLineEdit,QDoubleSpinBox,QComboBox,QDialogButtonBox,QMessageBox)
from composition import default_group,validate,LAYERS,POINTS,MODES


def combo(labels,values,default):
    box = QComboBox()
    for name,key in zip(labels,values):
        box.addItem(name,key)
    box.setCurrentIndex(max(0,box.findData(default)))
    return box


def spin(v,lo,hi):
    w = QDoubleSpinBox()
    w.setRange(lo,hi)
    w.setSingleStep(.05)
    w.setValue(v)
    return w


class Compose(QDialog):
    def __init__(self,panel,names):
        super().__init__(panel)
        self.panel = panel
        self.names = names
        cfg = panel.fine.data.get("composition",{})
        self.setWindowTitle("系列与图层 · 同一数据源")
        self.resize(850,630)
        layout = QVBoxLayout(self)
        hint = QLabel("每行对应来源表的一组。把不同组设为相同类别，再填写不同系列名。添加新组请在来源表增加列或记录。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.table = t = QTableWidget(len(names),5)
        t.setHorizontalHeaderLabels(["来源组","一级类别","系列","Y 轴","原始点排列"])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.rows = []
        for i,n in enumerate(names):
            g = cfg.get("groups",{}).get(n,default_group(n))
            widgets = [QLabel(n),QLineEdit(g["category"]),QLineEdit(g["series"]),
                       combo(["左","右"],["left","right"],g["side"]),
                       combo(["Jitter","Beeswarm","Strip","居中","右排空心圆","左排空心圆"],POINTS,g["points"])]
            for j,w in enumerate(widgets):
                t.setCellWidget(i,j,w)
            self.rows.append(widgets)
        layout.addWidget(t)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.mode = combo(["并列","叠放","堆叠柱"],MODES,cfg.get("mode"))
        self.gap = spin(cfg.get("gap",1),.5,3)
        self.right = QLineEdit(cfg.get("right",""))
        self.right.setPlaceholderText("右轴标题及单位")
        for w in (self.mode,QLabel("类别间距"),self.gap,self.right):
            row.addWidget(w)
        layout.addWidget(QLabel("按来源组调整图层。层次越大越靠前，偏移使用组宽作单位。堆叠仅适用于可相加的同单位非负柱。"))
        self.layers = grid = QTableWidget(len(names)*6,3)
        grid.setHorizontalHeaderLabels(["宽度倍率","水平偏移","层次"])
        grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        grid.setVerticalHeaderLabels([n+" · "+l for n in names for l in ("柱","密度","箱线","原始点","中心","误差")])
        for i,n in enumerate(names):
            for j,key in enumerate(LAYERS):
                a,b,z = cfg.get("groups",{}).get(n,default_group(n))["layers"][key]
                for col,w in enumerate((spin(a,.05,2),spin(b,-1,1),spin(z,1,30))):
                    if col==2:
                        w.setDecimals(0)
                        w.setSingleStep(1)
                    grid.setCellWidget(i*6+j,col,w)
        t.currentCellChanged.connect(lambda i,*_:grid.verticalScrollBar().setValue(i*6))
        layout.addWidget(grid)
        row = QHBoxLayout()
        layout.addLayout(row)
        for name,direction in (("左半琴 · 中箱 · 右空心点",True),("左空心点 · 中箱 · 右半琴",False)):
            b = QPushButton(name)
            b.clicked.connect(lambda _,right=direction:self.split_all(right))
            row.addWidget(b)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.detail = combo(["普通轴","Y 轴断开","内嵌局部放大"],["none","break","inset"],cfg.get("detail"))
        self.lo,self.hi = [QLineEdit(str(cfg.get(k,""))) for k in ("low","high")]
        self.corner = combo(["右上","左上","左下","右下"],range(4),cfg.get("corner"))
        for w in (self.detail,QLabel("省略或放大的 Y 区间"),self.lo,self.hi,self.corner):
            row.addWidget(w)
        B = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(B.Ok|B.Cancel|B.Reset)
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        buttons.button(B.Reset).clicked.connect(lambda:self.commit({}))
        layout.addWidget(buttons)

    def split_all(self,right):
        from composition import split
        for i,n in enumerate(self.names):
            spec = split(default_group(n),right)
            self.rows[i][4].setCurrentIndex(POINTS.index(spec["points"]))
            for j,key in enumerate(LAYERS):
                for col,v in enumerate(spec["layers"][key]):
                    self.layers.cellWidget(i*6+j,col).setValue(v)
        self.use_split = True

    def apply(self):
        cfg = dict(mode=self.mode.currentData(),gap=self.gap.value(),right=self.right.text().strip(),
                   detail=self.detail.currentData(),corner=self.corner.currentData(),groups={})
        try:
            if cfg["detail"]!="none":
                cfg.update(low=float(self.lo.text()),high=float(self.hi.text()))
            for i,n in enumerate(self.names):
                _,cat,series,side,points = self.rows[i]
                layers = {}
                for j,key in enumerate(LAYERS):
                    a,b,z = [self.layers.cellWidget(i*6+j,k).value() for k in range(3)]
                    layers[key] = [a,b,int(z)]
                cfg["groups"][n] = dict(category=cat.text().strip(),series=series.text().strip(),
                                         side=side.currentData(),points=points.currentData(),layers=layers)
            validate(cfg)
        except ValueError:
            QMessageBox.warning(self,"系列设置","类别与系列组合须唯一。右轴需标题和左轴数据，不能与断轴、放大或堆叠共用。请检查区间上下限。")
            return
        self.commit(cfg)

    def commit(self,cfg):
        if cfg and getattr(self,"use_split",False):
            self.panel.fine.data["layers"] = {n:["points","density","half","box"] for n in self.names}
        self.panel.fine.set_value("composition",cfg)
        if cfg and getattr(self,"use_split",False):
            self.panel.layers.obj = self.panel.doc.book.items[self.panel.doc.current]
            self.panel.layers.sync()
        self.accept()
