"""Page setup, selection alignment and uniform print styling."""
from PySide6.QtWidgets import (QWidget,QComboBox,QCheckBox,QDoubleSpinBox,QSpinBox,
                               QFormLayout,QStackedWidget)
from layout_geometry import align,ALIGN_MODES
from inspector import EditorStack
from layout_model import grid_panels
from publication_spec import ALLOWED_DPI,ALLOWED_FAMILIES


class PageSettings:
    def sections(self,form):
        selector = QComboBox()
        selector.addItems(["排列与对齐","整页尺寸","统一样式","分图位置","排版模板","独立标注"])
        stack = EditorStack()
        selector.currentIndexChanged.connect(stack.setCurrentIndex)
        form.addRow("Layout",selector)
        form.addRow(stack)
        self.selector = selector
        forms = []
        for _ in range(6):
            w = QWidget()
            stack.addWidget(w)
            box = QFormLayout(w)
            box.setContentsMargins(0,0,0,0)
            forms.append(box)
        arrange,size,style,position,template,notes = forms
        from note_tools import setup
        setup(self,template,notes)
        self.labels = QCheckBox("自动编号 A、B、C…")
        self.labels.toggled.connect(self.toggle_labels)
        arrange.addRow(self.labels)
        self.columns = QSpinBox()
        self.columns.setRange(1,8)
        self.columns.setValue(2)
        arrange.addRow("网格列数",self.columns)
        self.buttons(arrange,[("自动排列全部",self.grid),("全选",self.select_all)])
        self.mode = QComboBox()
        for key,label in zip(ALIGN_MODES,("左对齐","右对齐","顶部对齐","底部对齐","水平居中","垂直居中","水平等距","垂直等距")):
            self.mode.addItem(label,key)
        arrange.addRow("多选对齐",self.mode)
        self.buttons(arrange,[("应用对齐",self.align)])
        self.buttons(arrange,[("联动 X 轴…",lambda:self.edit_axis("x")),("联动 Y 轴…",lambda:self.edit_axis("y"))])
        self.buttons(arrange,[("编号提前",lambda:self.order(-1)),("编号推后",lambda:self.order(1))])
        arrange.addRow("Ctrl 多选 · Alt 暂停吸附",QWidget())
        self.dims = {}
        for key,title,lo,hi in (("width","页宽 mm",50,300),("height","页高 mm",40,360)):
            spin = self.dims[key] = QDoubleSpinBox()
            spin.setRange(lo,hi)
            spin.setDecimals(1)
            size.addRow(title,spin)
        self.dpi = QComboBox()
        for dpi in sorted(ALLOWED_DPI):
            self.dpi.addItem(f"{dpi} dpi",dpi)
        size.addRow("PNG",self.dpi)
        self.buttons(size,[("按比例调整页面与分图",self.resize_page)])
        from press import PROFILES
        self.profile = QComboBox()
        self.profile.addItem("沿用分图",None)
        for key,entry in PROFILES.items():
            self.profile.addItem(entry["name"],key)
        style.addRow("出版主题",self.profile)
        self.theme = QComboBox()
        for key,title in ((None,"沿用分图"),("color","色觉友好"),("muted","柔和"),("mono","灰阶")):
            self.theme.addItem(title,key)
        self.theme.setToolTip("统一基础色板，保留按组指定的颜色和点样式")
        style.addRow("基础色板",self.theme)
        self.family = QComboBox()
        self.family.addItem("沿用分图",None)
        self.family.setMinimumContentsLength(8)
        self.family.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for name in sorted(ALLOWED_FAMILIES):
            self.family.addItem(name,name)
        style.addRow("字体",self.family)
        self.uniform = {}
        for key,title,lo,hi in (("font_pt","字号 pt",4.9,22),("stroke_pt","线宽 pt",.1,4)):
            spin = self.uniform[key] = QDoubleSpinBox()
            spin.setRange(lo,hi)
            spin.setDecimals(1)
            spin.setSpecialValueText("沿用分图")
            spin.setSingleStep(.1)
            style.addRow(title,spin)
        self.linked = {}
        for key,label in (("lock","按组名锁定颜色"),("legend","共享组色图例 · 底部 12 mm"),
                          ("share_y","同量纲 · 共用 Y 范围和刻度")):
            box = self.linked[key] = QCheckBox(label)
            box.setToolTip("适用于描述图、Welch 和独立组方差分析。仅覆盖本页。")
            style.addRow(box)
        self.live = QCheckBox("实时应用到本页")
        style.addRow(self.live)
        for combo in (self.profile,self.family,self.theme):
            combo.currentIndexChanged.connect(self.live_update)
        for spin in self.uniform.values():
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(self.live_update)
        for box in self.linked.values():
            box.toggled.connect(self.live_update)
        self.live.toggled.connect(self.live_update)
        self.buttons(style,[("应用到所选",lambda:self.local_style(False)),("还原所选",lambda:self.local_style(True))])
        from PySide6.QtWidgets import QLabel
        self.legend_scope = QLabel()
        self.legend_scope.setWordWrap(True)
        style.addRow(self.legend_scope)
        self.buttons(style,[("所选共享图例",lambda:self.scope_legend(True)),("整页共享图例",lambda:self.scope_legend(False))])
        self.buttons(style,[("选中图例成员",self.select_legend),("关闭共享图例",self.clear_legend)])
        self.buttons(style,[("仅应用到本页",self.unify),("还原样式",lambda:self.page.change(
            uniform={k:v for k,v in self.page.item["uniform"].items() if k=="axis_groups"}))])
        return position

    def load_settings(self):
        item = self.page.item
        scope = item["uniform"].get("legend_sources")
        members = [chr(65+i) if item["labels"] else str(i+1) for i,p in enumerate(item["panels"])
                   if scope is None or p["graph"] in scope]
        self.legend_scope.setText("共享图例 · "+ "、".join(members) if item["uniform"].get("legend") else "未共享图例")
        self.busy = True
        self.profile.setCurrentIndex(max(0,self.profile.findData(item["uniform"].get("profile"))))
        for key,box in self.linked.items():
            box.setChecked(item["uniform"].get(key,False))
        self.labels.setChecked(item["labels"])
        self.dpi.setCurrentIndex(self.dpi.findData(item["dpi"]))
        for k,w in self.dims.items():
            w.setValue(item[k])
        self.theme.setCurrentIndex(max(0,self.theme.findData(item["uniform"].get("theme"))))
        self.family.setCurrentIndex(max(0,self.family.findData(item["uniform"].get("family"))))
        for k,w in self.uniform.items():
            w.setValue(item["uniform"].get(k,w.minimum()))
        self.busy = False
        self.status.setText(self.page.job.message)

    def toggle_labels(self,on):
        if not self.busy:
            self.safe(lambda:self.page.change(labels=on))

    def live_update(self,*_):
        if self.busy or not self.page:
            return
        from PySide6.QtCore import QSignalBlocker
        if self.sender() is self.linked["legend"] and self.linked["legend"].isChecked():
            with QSignalBlocker(self.linked["lock"]):
                self.linked["lock"].setChecked(True)
        if self.sender() is self.linked["lock"] and not self.linked["lock"].isChecked():
            with QSignalBlocker(self.linked["legend"]):
                self.linked["legend"].setChecked(False)
        if self.live.isChecked():
            self.safe(self.unify)

    def edit_axis(self,axis):
        from axis_dialog import edit
        edit(self.page,axis)

    def scope_legend(self,selected):
        from press import INDEPENDENT
        page = self.page
        panels = page.item["panels"]
        indexes = sorted(page.selected) if selected else range(len(panels))
        ids = list(dict.fromkeys(panels[i]["graph"] for i in indexes))
        if not ids:
            raise ValueError("请先选择需要共享图例的分图")
        items = self.doc.book.items
        if any(items[items[k]["source"]].get("plan",{}).get("method","describe") not in INDEPENDENT for k in ids):
            raise ValueError("请限选描述图或独立组均值图")
        cfg = dict(page.item["uniform"],legend=True,lock=True)
        if selected:
            cfg["legend_sources"] = ids
        else:
            cfg.pop("legend_sources",None)
        page.change(uniform=cfg)

    def clear_legend(self):
        cfg = self.page.item["uniform"].copy()
        if cfg.pop("legend_sources",None):
            cfg.pop("lock",None)
        cfg.pop("legend",None)
        self.page.change(uniform=cfg)

    def select_legend(self):
        cfg = self.page.item["uniform"]
        if not cfg.get("legend"):
            raise ValueError("当前未共享图例")
        ids = cfg.get("legend_sources")
        self.page.notes.clear()
        self.page.selected = {i for i,p in enumerate(self.page.item["panels"]) if not ids or p["graph"] in ids}
        self.page.sync()

    def local_style(self,reset):
        if not self.page.selected:
            raise ValueError("请先选中分图")
        cfg = self.page.item["uniform"].copy()
        styles = cfg.get("panel_styles",{}).copy()
        style = self.style_values()
        for i in self.page.selected:
            uid = self.page.item["panels"][i]["graph"]
            if reset:
                styles.pop(uid,None)
            else:
                styles[uid] = style
        self.page.change(uniform=dict(cfg,panel_styles=styles))

    def style_values(self):
        style = {k:w.value() for k,w in self.uniform.items() if w.value()>w.minimum()}
        if self.family.currentData():
            style["family"] = self.family.currentData()
        if self.theme.currentData():
            style["theme"] = self.theme.currentData()
        return style

    def unify(self):
        style = self.style_values()
        for key in ("axis_groups","panel_styles"):
            if key in self.page.item["uniform"]:
                style[key] = self.page.item["uniform"][key]
        if self.profile.currentData():
            style["profile"] = self.profile.currentData()
        style.update({k:True for k,v in self.linked.items() if v.isChecked()})
        if style.get("legend") and "legend_sources" in self.page.item["uniform"]:
            style["legend_sources"] = self.page.item["uniform"]["legend_sources"]
        if style.get("share_y") or style.get("lock"):
            from press import INDEPENDENT
            items = self.doc.book.items
            methods = [items[items[p["graph"]]["source"]].get("plan",{}).get("method","describe")
                       for p in self.page.item["panels"]]
            if style.get("share_y") and any(k not in INDEPENDENT for k in methods):
                raise ValueError("共享 Y 轴仅适用于同量纲描述图和独立组均值图")
            if style.get("lock") and not any(k in INDEPENDENT for k in methods):
                raise ValueError("请先加入描述图或独立组均值图")
        if style.get("share_y") and any(g["axis"]=="y" for g in style.get("axis_groups",[])):
            raise ValueError("请先解除分组 Y 轴联动")
        self.page.change(uniform=style)

    def resize_page(self):
        item = self.page.item
        w,h = self.dims["width"].value(),self.dims["height"].value()
        dx,dy = w/item["width"],h/item["height"]
        panels = [dict(p,x=p["x"]*dx,y=p["y"]*dy,w=p["w"]*dx,h=p["h"]*dy)
                  for p in item["panels"]]
        self.page.change(panels=panels,width=w,height=h,dpi=self.dpi.currentData())

    def grid(self):
        self.page.change(panels=grid_panels(self.page.item,self.columns.value()))

    def select_all(self):
        self.page.notes.clear()
        self.page.selected = set(range(len(self.page.item["panels"])))
        self.page.sync()

    def align(self):
        self.page.change(panels=align(self.page.item["panels"],self.page.selected,self.mode.currentData()))

    def order(self,delta):
        if len(self.page.selected)!=1:
            raise ValueError("请选中一张分图")
        i = next(iter(self.page.selected))
        panels = self.page.item["panels"].copy()
        if 0<=i+delta<len(panels):
            panels.insert(i+delta,panels.pop(i))
            self.page.selected = {i+delta}
            self.page.change(panels=panels)
