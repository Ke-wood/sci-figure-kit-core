"""Physical output settings. Commit the entire form as one undo step."""
from PySide6.QtWidgets import (QCheckBox,QComboBox,QDoubleSpinBox,QFormLayout,QLabel,
                               QPushButton,QWidget)
from publication_spec import ALLOWED_DPI,ALLOWED_FAMILIES,pixel_size,validate_publication


class Publication(QWidget):
    def __init__(self,fine):
        super().__init__()
        self.fine = fine
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.size = QComboBox()
        for name,values in (("原图尺寸",None),("单栏 · 85 mm",(85,70)),
                            ("中幅 · 120 mm",(120,85)),("双栏 · 180 mm",(180,105)),("自定义",())):
            self.size.addItem(name,values)
        form.addRow("版面",self.size)
        self.fields = {}
        for key,label,low,high,value in (("width_mm","宽 mm",50,300,180),
                ("height_mm","高 mm",40,360,105),("font_pt","字号 pt",4.9,22,4.9),
                ("stroke_pt","线宽 pt",.1,4,.1)):
            spin = QDoubleSpinBox()
            spin.setDecimals(1)
            spin.setRange(low,high)
            spin.setValue(value)
            spin.setSingleStep(.1 if key.endswith("pt") else 1)
            if key.endswith("pt"):
                spin.setSpecialValueText("沿用图形")
            spin.setKeyboardTracking(False)
            form.addRow(label,spin)
            self.fields[key] = spin
        self.family = QComboBox()
        self.family.setMinimumContentsLength(9)
        self.family.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.family.addItem("沿用图形",None)
        for family in sorted(ALLOWED_FAMILIES):
            self.family.addItem(family,family)
        form.insertRow(3,"字体",self.family)
        self.fields["font_pt"].setToolTip("基础字号，图标题另加 2 pt。选择沿用图形可恢复百分比控制。")
        self.fields["stroke_pt"].setToolTip("基础线宽，误差线仍可按比例独立调整。")
        self.dpi = QComboBox()
        for value in sorted(ALLOWED_DPI):
            self.dpi.addItem(f"{value} dpi",value)
        form.addRow("PNG",self.dpi)
        self.info = QLabel()
        self.info.setWordWrap(True)
        form.addRow(self.info)
        self.live = QCheckBox("实时应用尺寸与字体")
        form.addRow(self.live)
        self.reset = QPushButton("还原")
        self.submit = QPushButton("应用出版设置")
        form.addRow(self.reset,self.submit)
        self.size.currentIndexChanged.connect(self.preset)
        self.dpi.currentIndexChanged.connect(self.update_info)
        for key,w in self.fields.items():
            if key.endswith("mm"):
                w.valueChanged.connect(self.custom)
        self.family.currentIndexChanged.connect(self.update_info)
        self.live.toggled.connect(self.update_info)
        for key in ("font_pt","stroke_pt"):
            self.fields[key].valueChanged.connect(self.update_info)
        self.reset.clicked.connect(self.restore)
        self.submit.clicked.connect(self.commit)
        self.busy = False

    def bind(self):
        spec = self.fine.data.get("publication",{})
        self.busy = True
        self.dpi.setCurrentIndex(self.dpi.findData(spec.get("dpi",300)))
        self.family.setCurrentIndex(max(0,self.family.findData(spec.get("family"))))
        for key,w in self.fields.items():
            w.setValue(spec.get(key,{"width_mm":180,"height_mm":105}.get(key,w.minimum())))
        dims = (spec["width_mm"],spec["height_mm"]) if "width_mm" in spec else None
        self.size.setCurrentIndex(next((i for i in range(4) if self.size.itemData(i)==dims),4))
        self.busy = False
        self.binding = True
        self.preset()
        self.binding = False

    def preset(self,*_):
        if self.busy:
            return
        dims = self.size.currentData()
        self.busy = True
        for i,key in enumerate(("width_mm","height_mm")):
            self.fields[key].setEnabled(dims is not None)
            if dims:
                self.fields[key].setValue(dims[i])
        self.busy = False
        self.update_info()

    def custom(self,*_):
        if self.busy:
            return
        self.size.setCurrentIndex(4)
        self.update_info()

    def values(self):
        spec = {"dpi":self.dpi.currentData()}
        if self.family.currentData():
            spec["family"] = self.family.currentData()
        for key,w in self.fields.items():
            if (key.endswith("mm") and self.size.currentIndex()) or (
                    key.endswith("pt") and w.value()>w.minimum()):
                spec[key] = w.value()
        validate_publication(spec)
        return spec

    def update_info(self,*_):
        if self.busy:
            return
        try:
            spec = self.values()
            text = "PDF / SVG 保留矢量"
            if "width_mm" in spec:
                w,h = pixel_size(spec["width_mm"],spec["height_mm"],spec["dpi"])
                text = f"PNG  {w} × {h} px · "+text
            self.info.setText(text)
            self.submit.setEnabled(True)
            if self.live.isChecked() and not getattr(self,"binding",False):
                self.fine.set_value("publication",spec,"live-print")
        except ValueError as exc:
            self.info.setText(str(exc))
            self.submit.setEnabled(False)

    def restore(self):
        if "publication" in self.fine.data:
            self.fine.set_value("publication",{})
        self.bind()

    def commit(self):
        self.fine.set_value("publication",self.values())
