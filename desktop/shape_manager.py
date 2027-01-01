"""Management controls shared by all native template cards."""
from pathlib import Path
from PySide6.QtWidgets import (QHBoxLayout,QLineEdit,QComboBox,QPushButton,QCheckBox,
                               QFileDialog,QInputDialog)
from shape_catalog import ShapeCatalog,export_shape,import_shape,filter_shapes


class Manager:
    def __init__(self,d):
        self.d = d
        self.catalog = ShapeCatalog(d.library.directory)
        self.meta = {}
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索图型名称或分类")
        self.search.setClearButtonEnabled(True)
        d.left.addWidget(self.search)
        row = QHBoxLayout()
        self.category = QComboBox()
        self.category.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.starred = QCheckBox("仅星标")
        row.addWidget(self.category,1)
        row.addWidget(self.starred)
        d.left.addLayout(row)
        self.search.textChanged.connect(self.filter)
        self.category.currentIndexChanged.connect(self.filter)
        self.starred.toggled.connect(self.filter)
        d.left.addWidget(d.tiles,1)
        for pair in ((("star","☆ 星标"),("category","设置分类…")),
                     (("import","导入 JSON…"),("export","导出 JSON…"))):
            row = QHBoxLayout()
            for op,label in pair:
                b = QPushButton(label)
                b.clicked.connect(lambda _,key=op:self.action(key))
                row.addWidget(b)
                if op=="star":
                    self.star = b
            d.left.addLayout(row)
        d.tiles.currentRowChanged.connect(self.selected)

    def selected(self):
        name = self.d.list.currentText()
        self.star.setText("★ 取消星标" if self.meta.get(name,{}).get("favorite") else "☆ 星标")

    def refresh(self,reset=False):
        self.meta = self.catalog.list_all()
        d = self.d
        current = self.category.currentData()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("全部分类",None)
        self.category.addItem("未分类","")
        cats = set()
        for i in range(d.list.count()):
            name = d.list.itemText(i)
            entry = self.meta.get(name,{})
            cat = entry.get("category","")
            if cat:
                cats.add(cat)
            d.tiles.item(i).setText(("★ " if entry.get("favorite") else "")+name+("\n"+cat if cat else ""))
        for cat in sorted(cats,key=str.casefold):
            self.category.addItem(cat,cat)
        if not reset and current is not None:
            self.category.setCurrentIndex(max(0,self.category.findData(current)))
        self.category.blockSignals(False)
        if reset:
            self.starred.setChecked(False)
            self.search.clear()
        self.filter()
        self.selected()

    def filter(self):
        d = self.d
        names = [d.list.itemText(i) for i in range(d.list.count())]
        visible = set(filter_shapes(names,self.meta,self.search.text(),
                      category=self.category.currentData(),favorites_only=self.starred.isChecked()))
        for i,name in enumerate(names):
            d.tiles.item(i).setHidden(name not in visible)
        if d.list.currentText() not in visible:
            d.tiles.setCurrentRow(next((i for i,n in enumerate(names) if n in visible),-1))
        if hasattr(d,'worker'):
            d.worker.delay.start(50)
        if not visible and names:
            d.feedback.setText("没有匹配的图型，请调整筛选条件。")

    def action(self,op):
        d = self.d
        name = d.list.currentText()
        try:
            if op=="import":
                path = QFileDialog.getOpenFileName(d,"导入个人图型","","JSON (*.json)")[0]
                if not path:
                    return
                item = import_shape(path)
                existing = d.library.list_all()
                name = item["name"]
                if name in existing:
                    name,ok = QInputDialog.getText(d,"同名图型已存在","另存为",text=name+" (2)")
                    if not ok:
                        return
                    name = name.strip()
                d.library.save(name,item["shape"])
                try:
                    self.catalog.save(name,item["metadata"])
                except (ValueError,OSError):
                    d.run("load")
                    raise
                d.run("load")
                self.refresh(reset=True)
                d.tiles.setCurrentRow(d.list.findText(name))
                d.note.setText("已导入个人图型，请预览并确认目标组。")
                return
            if not name:
                raise ValueError("请先选择图型")
            if op=="export":
                path = QFileDialog.getSaveFileName(d,"导出个人图型","shape.json","JSON (*.json)")[0]
                if not path:
                    return
                if Path(path).resolve() in {p.resolve() for p in (d.library.path,self.catalog.path,d.panel.doc.styles.library.path)}:
                    raise ValueError("不能覆盖工作台模板库")
                export_shape(path,name,d.list.currentData(),**self.catalog.metadata(name))
                d.note.setText("已导出图型、编组名称和分类信息。")
                return
            if op=="star":
                self.catalog.toggle_favorite(name)
            if op=="category":
                cat,ok = QInputDialog.getText(d,"设置分类","分类名称 · 留空移出分类",
                                              text=self.meta.get(name,{}).get("category",""))
                if not ok:
                    return
                self.catalog.set_category(name,cat)
            self.refresh()
        except (ValueError,OSError) as exc:
            d.note.setText(str(exc))
