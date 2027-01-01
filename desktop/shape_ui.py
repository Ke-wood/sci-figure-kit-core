"""Reusable native graph recipes, kept separate from the publication style library."""
from PySide6.QtWidgets import (QDialog,QFormLayout,QComboBox,QLabel,QLineEdit,QPushButton,
                               QHBoxLayout,QMessageBox)
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QVBoxLayout,QTableWidget,QHeaderView,QTableWidgetItem
from result_preview import Image
from shape_preview import Previews,Tiles
from shape_library import apply_mapping
from native_ui import publish
from shape_library import Shapes,capture,apply_recipe
from native_layers import LABELS,visible


class Templates(QDialog):
    def __init__(self,panel,host=None):
        super().__init__(panel)
        self.panel = panel
        self.host = host
        self.docked = host is not None
        self.uid = panel.doc.current
        self.setWindowTitle("个人图型 · 跨组复用")
        self.setMinimumWidth(420)
        self.library = Shapes(panel.doc.styles.library.directory)
        self.names = list(panel.layers.names)
        if self.docked:
            self.setMinimumWidth(265)
            self.setWindowFlags(Qt.WindowType.Widget)
        box = QVBoxLayout(self) if self.docked else QHBoxLayout(self)
        self.left = QVBoxLayout()
        box.addLayout(self.left,2)
        self.tiles = Tiles()
        from shape_manager import Manager
        self.manager = Manager(self)
        self.pins = {}
        compare_row = QHBoxLayout()
        self.pin = QPushButton("＋ 加入比较")
        self.pin.clicked.connect(self.pin_current)
        self.compare = QPushButton("并排比较")
        self.compare.clicked.connect(self.review)
        self.clear_pins = QPushButton("清空")
        self.clear_pins.setToolTip("清空全部比较候选")
        self.clear_pins.clicked.connect(self.reset_compare)
        compare_row.addWidget(self.pin)
        compare_row.addWidget(self.compare)
        compare_row.addWidget(self.clear_pins)
        self.left.addLayout(compare_row)
        self.drag_slot = QComboBox()
        self.drag_slot.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.drag_slot.setToolTip("拖到画布中单个数据组时使用的来源组")
        self.left.addWidget(self.drag_slot)
        right = QVBoxLayout()
        box.addLayout(right,3)
        self.image = Image()
        right.addWidget(self.image,1)
        if self.docked:
            self.image.setMaximumHeight(165)
        self.feedback = QLabel()
        self.feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.feedback.setWordWrap(True)
        right.addWidget(self.feedback)
        from PySide6.QtWidgets import QWidget
        self.options = QWidget()
        form = QFormLayout(self.options)
        form.setContentsMargins(0,0,0,0)
        if self.docked:
            self.tiles.setMinimumHeight(125)
            self.tiles.setMaximumHeight(360)
            toggle = QPushButton("保存、命名与自定义映射")
            toggle.setCheckable(True)
            toggle.toggled.connect(self.options.setVisible)
            right.addWidget(toggle)
            self.options.hide()
        right.addWidget(self.options)
        self.resize(850,min(790,self.screen().availableGeometry().height()-60))
        self.source,self.target = QComboBox(),QComboBox()
        for combo in (self.source,self.target):
            combo.addItem("全部数据组 · 按顺序",None)
            for name in self.names:
                combo.addItem(name,name)
        form.addRow("收藏范围",self.source)
        self.title = QLineEdit()
        self.title.setMaxLength(80)
        self.title.setPlaceholderText("输入新图型名称")
        form.addRow("名称",self.title)
        row = QHBoxLayout()
        for op,label in [("save","保存当前组合"),("rename","改名"),("remove","移除图型")]:
            b = QPushButton(label)
            b.clicked.connect(lambda _,action=op:self.run(action))
            row.addWidget(b)
        form.addRow(row)
        self.list = QComboBox(self)
        self.list.currentIndexChanged.connect(self.describe)
        self.list.hide()
        self.tiles.currentRowChanged.connect(self.list.setCurrentIndex)
        self.target.addItem("自定义映射…","")
        self.mapping = QTableWidget(len(self.names),2)
        self.mapping.setHorizontalHeaderLabels(["目标数据组","使用模板组"])
        self.mapping.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.mapping.setFixedHeight(135)
        self.mapping.verticalHeader().hide()
        self.mapping.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.slots = []
        for i,name in enumerate(self.names):
            self.mapping.setItem(i,0,QTableWidgetItem(name))
            combo = QComboBox()
            combo.currentIndexChanged.connect(self.request)
            self.mapping.setCellWidget(i,1,combo)
            self.slots.append(combo)
        self.target.currentIndexChanged.connect(self.describe)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        form.addRow(self.summary)
        form.addRow("应用到",self.target)
        form.addRow(self.mapping)
        self.note = QLabel("替换所选组的图层、符号和组内编组。保留目标数据、误差定义与显著性结果。")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.note)
        row = QHBoxLayout()
        for op,label in [("reuse","直接复用当前组"),("apply","应用到当前图")]:
            button = QPushButton(label)
            button.clicked.connect(lambda _,action=op:self.run(action))
            if op=="apply":
                self.apply = button
                button.setObjectName('applyRecipe')
                button.setEnabled(False)
            if self.docked and op=='reuse':
                form.addRow(button)
            else:
                row.addWidget(button)
        right.addLayout(row)
        self.key = None
        self.keys = set()
        self.default_keys = set()
        self.worker = Previews(self)
        self.run("load")

    def describe(self):
        self.tiles.setCurrentRow(self.list.currentIndex())
        recipe = self.list.currentData()
        self.drag_slot.clear()
        if recipe:
            for i in range(len(recipe["layers"])):
                self.drag_slot.addItem(f"拖入单组 · 使用模板组 {i+1}",str(i))
        self.drag_slot.setVisible(self.drag_slot.count()>1)
        custom = self.target.currentData()==""
        self.mapping.setVisible(custom)
        if custom and recipe:
            for i,combo in enumerate(self.slots):
                combo.blockSignals(True)
                combo.clear()
                combo.addItem("保留原样",None)
                for k in range(len(recipe["layers"])):
                    roles = [label for role,label in LABELS.items() if role!="sig" and visible(recipe["layers"][str(k)],role)]
                    combo.addItem(f"{k+1} · "+"、".join(roles),str(k))
                combo.setCurrentIndex(1 if combo.count()==2 else i+1 if i+1<combo.count() else 0)
                combo.blockSignals(False)
        self.request()
        if recipe is None:
            self.summary.setText("可先收藏当前组合，也可直接把一个组套用到其他组。")
            return
        flags = recipe["layers"]
        count = len(recipe["native"].get("extra",[]))
        roles = [label for role,label in LABELS.items() if role!="sig" and any(visible(f,role) for f in flags.values())]
        self.summary.setText(f"{len(flags)} 组 · {count} 个副本 · "+"、".join(roles))

    def selection(self,recipe):
        dest = self.target.currentData()
        if dest=="":
            return {n:c.currentData() for n,c in zip(self.names,self.slots) if c.currentData() is not None}
        targets = [dest] if dest else self.names
        n = len(recipe["layers"])
        if n not in (1,len(targets)):
            raise ValueError("组数不同，请选择自定义映射")
        return {t:str(i%n) for i,t in enumerate(targets)}

    def description(self):
        return "，".join(f"{t} ← {int(s)+1}" for t,s in self.key[1])

    def review(self):
        from shape_compare import compare
        compare(self)

    def reset_compare(self):
        self.pins.clear()
        self.sync_compare()

    def sync_compare(self):
        self.clear_pins.setEnabled(bool(self.pins))
        self.pin.setEnabled(self.key in self.worker.cache and (len(self.pins)<4 or self.key in self.pins))
        self.pin.setText("移出比较" if self.key in self.pins else "＋ 加入比较")
        self.compare.setEnabled(len(self.pins)>=2)
        self.compare.setText(f"并排比较 · {len(self.pins)}/4")
        self.compare.setToolTip("\n".join(k[0] for k in self.pins) or "选择 2–4 个预览进行比较")
        self.pin.setToolTip("再次点选相同图型与映射可以移出比较")

    def pin_current(self):
        if self.key in self.pins:
            del self.pins[self.key]
        elif self.key in self.worker.cache and len(self.pins)<4:
            self.pins[self.key] = self.worker.cache[self.key]
        self.sync_compare()

    def rebuild(self,preserve=False):
        self.worker.context = None
        self.pins.clear()
        self.worker.drop.clear()
        self.worker.epoch += 1
        self.worker.cache.clear()
        self.worker.queue.clear()
        self.keys.clear()
        self.default_keys = set()
        was = self.tiles.blockSignals(True)
        self.tiles.clear()
        for i in range(self.list.count()):
            self.tiles.addItem(self.list.itemText(i))
            recipe = self.list.itemData(i)
            n = len(recipe["layers"])
            mapping = {t:str(j%n) for j,t in enumerate(self.names) if n==1 or j<n}
            key = (self.list.itemText(i),tuple(mapping.items()))
            self.default_keys.add(key)
            tile = self.tiles.item(i)
            tile.setData(Qt.ItemDataRole.UserRole,key)
            tile.setToolTip("默认映射缩略图 · 选中后拖至画布确认应用")
            self.worker.queue[key] = None
            self.keys.add(key)
        if preserve:
            self.tiles.setCurrentRow(self.list.currentIndex())
            self.request()
        else:
            self.describe()
        self.tiles.blockSignals(was)
        if preserve:
            self.manager.refresh()

    def request(self):
        self.worker.drop.clear()
        self.apply.setEnabled(False)
        if self.key and self.key not in self.default_keys:
            self.worker.queue.pop(self.key,None)
            self.keys.discard(self.key)
            self.worker.cache.pop(self.key,None)
        self.image.display(None)
        self.key = None
        self.sync_compare()
        self.feedback.setText("选择图型，可拖到预览区或主画布确认应用")
        recipe = self.list.currentData()
        if recipe is None:
            return
        try:
            mapping = self.selection(recipe)
            key = (self.list.currentText(),tuple(mapping.items()))
            self.key = key
            self.keys.add(key)
            if key in self.worker.cache:
                self.ready(key)
            else:
                self.worker.queue[key] = apply_mapping(self.panel.fine.data,mapping,recipe)
                self.feedback.setText("正在用当前数据绘制…")
        except ValueError as exc:
            self.feedback.setText(str(exc))
        self.worker.delay.start()

    def problem(self,key,error):
        if key==self.key:
            self.feedback.setText(error)

    def ready(self,key):
        pix,fine,hints = self.worker.cache[key]
        tile = self.tiles.item(self.list.findText(key[0]))
        if tile and tile.data(Qt.ItemDataRole.UserRole)==key:
            tile.setIcon(QIcon(pix.scaled(self.tiles.iconSize()*2,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)))
        if key==self.key:
            self.sync_compare()
            self.image.display(pix)
            self.apply.setEnabled(True)
            warnings = " · ".join(hints)
            hidden = [n for n,_ in key[1] if "no_error" in fine["layers"][n]]
            if hidden:
                warnings = "主误差线已隐藏 · "+"、".join(hidden)+"  "+warnings
            self.feedback.setToolTip(warnings)
            self.feedback.setText(("拖到目标组 · " if self.docked else "拖至画布确认应用 · ")+
                                  (warnings[:42 if self.docked else 110] or "请复核误差表达与标注"))

    def keyPressEvent(self,event):
        if self.docked and event.key()==Qt.Key.Key_Escape:
            self.worker.drop.clear()
            event.accept()
            return
        super().keyPressEvent(event)

    def applied(self):
        if self.docked:
            self.worker.refresh()
        else:
            self.accept()

    def run(self,op):
        panel = self.panel
        if self.worker.current() is None:
            self.reject()
            return
        if self.worker.stamp!=self.worker.current():
            self.worker.refresh()
            return
        title = self.title.text().strip()
        old = self.list.currentText()
        try:
            if op in ("save","reuse"):
                obj = dict(panel.layers.obj,appearance=dict(panel.layers.obj["appearance"],fine=panel.fine.data))
                source = self.source.currentData()
                if op=="reuse" and source is None:
                    raise ValueError("请先在收藏范围选择一个来源组")
                recipe = capture(obj,[source] if source else self.names)
                if op=="save":
                    self.library.save(title,recipe)
            if op in ("apply","reuse"):
                if op=="apply":
                    recipe = self.list.currentData()
                    if recipe is None:
                        raise ValueError("请先选择个人图型")
                dest = self.target.currentData()
                if op=="reuse" and dest=="":
                    raise ValueError("直接复用请选择目标组或全部组")
                targets = [dest] if dest else self.names
                if op=="reuse":
                    targets = [n for n in targets if n!=source]
                    if not targets:
                        raise ValueError("请选择不同的目标组")
                if op=="apply":
                    if not self.apply.isEnabled() or self.key not in self.worker.cache:
                        raise ValueError("请等待有效预览")
                    updated = self.worker.cache[self.key][1]
                else:
                    updated = apply_recipe(panel.fine.data,targets,recipe)
                publish(panel,updated)
                self.applied()
                return
            if op=="rename":
                self.library.rename(old,title)
                if old in self.manager.meta:
                    self.manager.catalog.rename(old,title)
            if op=="remove":
                if QMessageBox.question(self,"移除个人图型",f"移除「{old}」？已应用图形保持原样。")!=QMessageBox.StandardButton.Yes:
                    return
                self.library.remove(old)
                if old in self.manager.meta:
                    self.manager.catalog.remove(old)
            items = self.library.list_all()
            self.list.blockSignals(True)
            self.tiles.blockSignals(True)
            self.list.clear()
            for label,item in items.items():
                self.list.addItem(label,item)
            self.list.setCurrentIndex(max(0,self.list.findText(title)))
            self.rebuild()
            self.list.blockSignals(False)
            self.tiles.blockSignals(False)
            self.manager.refresh(reset=op in ("save","rename"))
            self.title.clear()
            if op!="load":
                self.note.setText("个人图型库已更新。")
        except (ValueError,OSError) as exc:
            self.note.setText(str(exc))
