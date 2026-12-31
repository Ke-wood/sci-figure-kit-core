"""Graph-specific property editor. Each change emits a fresh style fragment."""
import json
from methods import MODEL_SCRIPTS
from pathlib import Path
from copy import deepcopy

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget,QFormLayout,QComboBox,QLineEdit,QCheckBox,
                               QPushButton,QColorDialog,QSpinBox,QLabel,QStackedWidget)
from graph_axes import validate_axis,axis_values
from graph_style import dimensions,LIMITS
from methods import GROUP_EFFECTS,PAIR_EFFECTS
from canvas_controls import Symbols,Positions
from publication_controls import Publication
from inspector import EditorStack


class FineControls(QWidget):
    def __init__(self,panel):
        super().__init__()
        self.panel = panel
        self.busy = True
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.section = QComboBox()
        self.stack = EditorStack()
        self.section.currentIndexChanged.connect(lambda *_: self.stack.setCurrentIndex(self.section.currentData() or 0))
        form.addRow("精细编辑",self.section)
        form.addRow(self.stack)
        self.message = QLabel()
        self.message.setWordWrap(True)
        form.addRow(self.message)
        self.forms = []
        for _ in range(4):
            box = QWidget()
            self.stack.addWidget(box)
            layout = QFormLayout(box)
            layout.setContentsMargins(0,0,0,0)
            self.forms.append(layout)
        axes,groups,errors,sig = self.forms
        self.symbols = Symbols(self)
        self.positions = Positions(self)
        self.stack.addWidget(self.symbols)
        self.stack.addWidget(self.positions)
        self.publication = Publication(self)
        self.stack.addWidget(self.publication)
        from press_controls import Press
        self.press = Press(self)
        self.stack.addWidget(self.press)
        self.axis = QComboBox()
        self.axis.currentIndexChanged.connect(self.load_axis)
        axes.addRow("坐标轴",self.axis)
        self.fields = {}
        for name,title in zip(("min","max","step"),("最小值","最大值","主刻度间距")):
            field = QLineEdit()
            field.setPlaceholderText("自动")
            field.returnPressed.connect(self.apply_axis)
            axes.addRow(title,field)
            self.fields[name] = field
        self.action(axes,"自动范围",lambda: self.apply_axis(True),"应用范围与刻度",lambda: self.apply_axis())
        self.group = QComboBox()
        self.group.setMinimumContentsLength(7)
        self.group.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        groups.addRow("分组",self.group)
        self.group.currentIndexChanged.connect(self.load_colors)
        self.swatch = self.action(groups,"组色",lambda:self.pick(True),"使用主题色",lambda:self.pick(True,True))
        self.ink = self.action(errors,"线色",lambda:self.pick(False),"默认颜色",lambda:self.pick(False,True))
        self.line = QComboBox()
        self.line.addItems(["实线","虚线","点线"])
        self.line.currentIndexChanged.connect(lambda i:self.set_value("line",("solid","dashed","dotted")[i]))
        errors.addRow("线型",self.line)
        self.posthoc = QCheckBox("显示校正后 p 值")
        self.posthoc.toggled.connect(lambda v:self.set_value("posthoc",v))
        sig.addRow(self.posthoc)
        self.spins = {}
        for key,title,value in (("width","线宽 %",100),("cap","端帽 pt",3),("opacity","色带不透明度 %",16),
                                ("rise","垂直偏移",0),("offset","水平偏移",0),("spacing","额外层距 %",0)):
            spin = QSpinBox()
            spin.setRange(*LIMITS[key])
            spin.setKeyboardTracking(False)
            if key=="cap":
                spin.setMinimum(-1)
                spin.setSpecialValueText("自动")
                spin.setToolTip("0 隐藏端帽，自动沿用各图原始样式")
                value = -1
            spin.valueChanged.connect(lambda v,k=key:self.set_value(k,v,k))
            (errors if key in ("width","cap","opacity") else sig).addRow(title,spin)
            self.spins[key] = spin,value
        self.action(errors,"细线短帽",lambda:self.preset("light"),"粗线长帽",lambda:self.preset("strong"))
        self.action(errors,"恢复误差样式",lambda:self.preset("error"),"出版预览",self.show_proof)
        self.action(sig,"紧凑标注",lambda:self.preset("compact"),"舒展标注",lambda:self.preset("open"))
        self.action(sig,"恢复标注位置",lambda:self.preset("sig"),"出版预览",self.show_proof)

    def show_proof(self):
        doc = self.panel.doc
        doc.sections["proof"].expand()
        doc.side.widget(0).reveal(doc.sections["proof"])

    def preset(self,key):
        doc = self.panel.doc
        obj = doc.book.items[doc.current]
        style = deepcopy(obj.get("appearance",{}))
        if not style:
            from graph_style import resolve
            style = deepcopy(resolve(obj,doc.book.items[obj["source"]].get("plan",{})))
        fine = style.setdefault("fine",{})
        if key in ("light","strong"):
            if self.forms[2].isRowVisible(self.line):
                width,cap = (80,2) if key=="light" else (145,5)
                fine.update(width=width,cap=cap,line="solid")
            else:
                fine["opacity"] = 10 if key=="light" else 28
        elif key=="error":
            for field in ("width","cap","line","opacity","ink"):
                fine.pop(field,None)
        elif key=="sig":
            for field in ("rise","spacing","offset"):
                fine.pop(field,None)
            ids = {h[1] for h in doc.plot.hits if h[0]=="sig"}
            if "moves" in fine:
                fine["moves"] = {k:v for k,v in fine["moves"].items() if k not in ids and not k.startswith("sig-")}
                if not fine["moves"]:
                    fine.pop("moves")
        else:
            fine.update(rise=0 if key=="compact" else 5,offset=0)
            if self.forms[3].isRowVisible(self.spins["spacing"][0]):
                fine["spacing"] = 0 if key=="compact" else 6
        self.panel.apply_change(dict(obj,appearance=style),refresh=True)

    def action(self,layout,a,callback,b,reset):
        first,second = QPushButton(a),QPushButton(b)
        first.clicked.connect(callback)
        second.clicked.connect(reset)
        layout.addRow(first,second)
        return first

    def bind(self,style,plan,report,plot):
        self.busy = True
        self.data = deepcopy(style.get("fine",{}))
        method = plan.get("method")
        self.method = method
        axes = {"x":"X · Mean expression","y":"Y · log₂FC"} if style["view"]=="ma" else dimensions(method)
        self.setVisible(True)
        old = self.axis.currentData()
        self.axis.clear()
        for key,label in axes.items():
            self.axis.addItem(label,key)
        self.axis.setCurrentIndex(max(0,self.axis.findData(old)))
        names = []
        band = (method in ("fit","dose","km") or
                method in ("ols","logistic","partial") and style["view"] in ("prediction","adjusted") and
                not (report and "Encoding" in report.tables and any(
                    r[0]==plan["variables"][1] for r in report.tables["Encoding"][1:])))
        if not method:
            names = [row[0] for row in plot.groups]
        elif method=="expr_qc" and report.snapshot:
            names = list(dict.fromkeys(r[1] for r in report.tables["Samples"][1:]))
        elif (axes or method in ("pca","cluster")) and not band and report.snapshot and method not in ("deseq2","limma","limma_log","edger","ora","gsea","volcano","forest","enrich"):
            try:
                req = json.loads((Path(report.tmp.name)/"request.json").read_text("utf8"))
                names = (req["source_columns"][-2:] if method in PAIR_EFFECTS
                         else list(dict.fromkeys(str(r[0]) for r in req["rows"])))
                if method in ("cluster","pca"):
                    names = (list(dict.fromkeys(r[1] for r in req["rows"]))
                             if req["source_layout"]=="GroupedMatrix" and style["view"] not in ("loadings","scree") else [])
                if method in ("two_post","three"):
                    names = list(dict.fromkeys(r[1] for r in req["rows"]))
            except (OSError,ValueError,KeyError):
                names = []
        group = self.group.currentText()
        self.group.clear()
        self.group.addItems(names)
        self.group.setCurrentText(group)
        self.publication.bind()
        self.press.bind()
        self.symbols.bind(names)
        self.positions.bind(plot)
        old = self.section.currentData()
        self.section.clear()
        post = method in GROUP_EFFECTS
        for i,(name,show) in enumerate((("坐标轴",axes),("分组配色",names),
                ("置信带" if band else "误差线",axes or band or style["view"] in ("estimates","hr","calibration","auc","effects")),("显著性标注",post or plan.get("annotation","none")!="none"),
                ("数据点",method not in (*MODEL_SCRIPTS,"joint","expr_qc","intervals","factorial","cluster","pearson","spearman") and
                 (method!="pca" or style["view"] not in ("loadings","scree"))),("文字位置",True),("出版设置",True),("出版主题与误差",True))):
            if show:
                self.section.addItem(name,i)
        self.section.setCurrentIndex(max(0,self.section.findData(old)))
        self.line.setCurrentIndex(("solid","dashed","dotted").index(self.data.get("line","solid")))
        self.forms[2].setRowVisible(self.line,not band)
        self.posthoc.setVisible(post)
        self.posthoc.setChecked(self.data.get("posthoc",False))
        for key,(spin,value) in self.spins.items():
            spin.setValue(self.data.get(key,value))
            if key in ("width","cap","opacity"):
                self.forms[2].setRowVisible(spin,band==(key=="opacity"))
            elif key=="spacing":
                self.forms[3].setRowVisible(spin,plan.get("annotation")=="brackets")
            else:
                spin.setSuffix(" pt" if post else " %")
        self.busy = False
        self.load_axis()
        self.load_colors()

    def load_axis(self,*_):
        if self.busy:
            return
        self.message.clear()
        key = self.axis.currentData()
        spec = self.data.get("axes",{}).get(key,{})
        for k,w in self.fields.items():
            w.setText(str(spec.get(k,"")))
        log = self.method=="dose" and key=="x"
        self.fields["step"].setEnabled(not log)
        self.fields["step"].setPlaceholderText("对数刻度" if log else "自动")

    def apply_axis(self,reset=False):
        key = self.axis.currentData()
        axes = self.data.get("axes",{}).copy()
        try:
            spec = {} if reset else {k:float(w.text()) for k,w in self.fields.items() if w.isEnabled() and w.text().strip()}
            log = self.method=="dose" and key=="x"
            validate_axis(spec,log)
            if "min" in spec and "max" in spec:
                axis_values(spec,spec["min"],spec["max"],log)
        except ValueError as exc:
            self.message.setText(str(exc) if not str(exc).isascii() else "请输入有效数字")
            return
        if spec:
            axes[key] = spec
        else:
            axes.pop(key,None)
        self.set_value("axes",axes)
        self.load_axis()

    def load_colors(self,*_):
        if self.busy:
            return
        for button,title,color in ((self.swatch,"组色",self.data.get("colors",{}).get(self.group.currentText())),
                                   (self.ink,"颜色",self.data.get("ink"))):
            button.setText(color or title)
            button.setStyleSheet(f"border-bottom: 5px solid {color};" if color else "")

    def pick(self,group,reset=False):
        name = self.group.currentText()
        colors = self.data.get("colors",{}).copy()
        value = None
        if not reset:
            initial = colors.get(name) if group else self.data.get("ink")
            chosen = QColorDialog.getColor(QColor(initial or "#0072b2"),self,"选择颜色")
            if not chosen.isValid():
                return
            value = chosen.name()
        if group:
            colors.pop(name,None)
            if value:
                colors[name] = value
            self.set_value("colors",colors)
        else:
            self.set_value("ink",value)
        self.load_colors()

    def set_value(self,key,value,merge=None):
        if self.busy:
            return
        if value is None or value=={} or (key=="cap" and value==-1):
            self.data.pop(key,None)
        else:
            self.data[key] = value
        self.panel.changed(merge=merge)
