from PySide6.QtWidgets import QComboBox,QFormLayout,QLabel,QWidget,QCheckBox,QPushButton
from PySide6.QtCore import Qt
from press import PROFILES,INDEPENDENT,SPREAD


class Press(QWidget):
    def __init__(self,fine):
        super().__init__()
        self.fine = fine
        self.busy = True
        form = QFormLayout(self)
        form.setContentsMargins(0,0,0,0)
        self.profile = QComboBox()
        self.profile.addItem("沿用图形","")
        for key,entry in PROFILES.items():
            self.profile.addItem(entry["name"],key)
        form.addRow("出版主题",self.profile)
        self.compare = QPushButton("并排预览当前图的三套主题…")
        self.compare.clicked.connect(self.gallery)
        form.addRow(self.compare)
        self.swatch = QLabel()
        form.addRow(self.swatch)
        self.smart = QCheckBox("刻度与显著性标注自动避让")
        form.addRow(self.smart)
        self.legend = QComboBox()
        for name,key in (("沿用图形","original"),("智能位置","auto"),("图外右侧","right"),("顶部","top")):
            self.legend.addItem(name,key)
        form.addRow("图例",self.legend)
        self.spread = QComboBox()
        self.spread.addItem("沿用分析","")
        for key,label in zip(SPREAD,("SD","SEM","95% t CI","95% Bootstrap CI")):
            self.spread.addItem(label,key)
        form.addRow("均值误差",self.spread)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.hint)
        self.profile.currentIndexChanged.connect(self.select)
        self.legend.currentIndexChanged.connect(self.change)
        self.smart.toggled.connect(self.change)
        self.spread.currentIndexChanged.connect(self.change)

    def gallery(self):
        from profile_gallery import compare
        compare(self)

    def bind(self):
        self.busy = True
        data = self.fine.data
        cfg = data.get("press",{})
        self.profile.setCurrentIndex(max(0,self.profile.findData(cfg.get("profile",""))))
        self.smart.setChecked(cfg.get("smart",False))
        self.legend.setCurrentIndex(self.legend.findData(cfg.get("legend","original")))
        self.spread.setCurrentIndex(self.spread.findData(data.get("spread","")))
        self.spread.setEnabled((self.fine.method or "describe") in INDEPENDENT)
        self.busy = False
        self.info()

    def info(self):
        entry = PROFILES.get(self.profile.currentData())
        self.swatch.setText("" if not entry else " ".join(f'<span style="color:{c}">■</span>' for c in entry["palette"]))
        text = "期刊风格参考，手动出版参数优先。"
        if entry:
            text = f"{entry['family']} · {entry['font_pt']} pt · {entry['stroke_pt']} pt\n"+text
        text += "\n"+("只改变图中均值误差。Bootstrap 按组重采样 2000 次。" if self.spread.isEnabled()
                       else "保留来源区间定义，可调整显示样式。")
        self.hint.setText(text)

    def select(self):
        if self.busy:
            return
        self.busy = True
        self.smart.setChecked(bool(self.profile.currentData()))
        self.legend.setCurrentIndex(self.legend.findData("auto" if self.profile.currentData() else "original"))
        entry = PROFILES.get(self.profile.currentData())
        if entry:
            from PySide6.QtCore import QSignalBlocker
            with QSignalBlocker(self.fine.panel.grid):
                self.fine.panel.grid.setChecked(entry["grid"])
        self.busy = False
        self.change()

    def change(self):
        if self.busy or self.fine.busy:
            return
        data = self.fine.data
        key = self.profile.currentData()
        legend = self.legend.currentData()
        if key or self.smart.isChecked() or legend!="original":
            data["press"] = dict(profile=key,legend=legend,smart=self.smart.isChecked())
        else:
            data.pop("press",None)
        if self.spread.isEnabled() and self.spread.currentData():
            data["spread"] = self.spread.currentData()
        else:
            data.pop("spread",None)
        self.info()
        self.fine.panel.changed()
