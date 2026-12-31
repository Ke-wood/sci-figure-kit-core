"""Searchable analysis catalog and non-mutating input checks."""
from collections import Counter
from PySide6.QtCore import Qt,QTimer,QSignalBlocker
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QVBoxLayout,QFormLayout,QScrollArea,
    QLabel,QListWidget,QListWidgetItem,QLineEdit,QComboBox,QAbstractItemView)
from methods import MATCHED,MODEL_SCRIPTS,MATRIX_METHODS,EXPRESSION,prepare_input
from sheet_formats import descriptive,layout
from linked import summarize


def profile(d):
    table = d.book.items[d.source.currentData()]
    kind = layout(table)
    rows = [r for r in table["rows"] if any(v.strip() for v in r)]
    from sheet_formats import headers
    cols = headers(table)
    counts = {}
    if kind=="Column":
        counts = {name:sum(bool(r[i].strip()) for r in rows) for i,name in enumerate(cols)}
    elif kind=="Long":
        counts = Counter(r[0].strip() for r in rows if r[0].strip() and r[1].strip())
    missing = sum(not v.strip() for row in rows for v in row)
    d.profile.setText(f"{len(rows)} 个非空行   ·   {len(cols)} 列   ·   行内空白 {missing} 格")
    maximum = max(counts.values(),default=0) or 1
    for i,bar in enumerate(d.bars):
        bar.hide()
    for bar,(name,n) in zip(d.bars,counts.items()):
        bar.setRange(0,maximum)
        bar.setValue(n)
        bar.setFormat(f"{name[:30]}     {n}")
        bar.show()
    d.bar_title.setVisible(bool(counts))
    d.bar_title.setText("各组非空观测数"+(" · 仅展示前 6 组" if len(counts)>6 else ""))


def family(key):
    if key=="describe":
        return "Σ   描述统计"
    if key in MATCHED:
        return "↔   配对与重复测量"
    if key in MODEL_SCRIPTS or key in ("fit","dose"):
        return "ƒ   回归与预测"
    if key in EXPRESSION:
        return "Δ   差异分析"
    if key in MATRIX_METHODS:
        return "▦   矩阵与降维"
    if key in ("intervals","forest","enrich","volcano"):
        return "◇   结果可视化"
    if key in ("factorial","three","two_post"):
        return "×   多因素设计"
    return "∑   独立组比较"


def inspect_input(d,table,key):
    if key=="describe":
        groups = summarize(descriptive(table),d.error.currentText())
        return "   ·   ".join(f"{g}  n={len(values)}" for g,values,*_ in groups[:6])
    plan = d.build_plan(preview=True)
    request = prepare_input(table,plan,items=d.book.items)
    rows = request["rows"]
    if layout(table) in ("Column","Long") and key not in ("pair_py","pair_r"):
        counts = Counter(row[0] for row in rows)
        if len(counts)<2:
            raise ValueError("当前方法需要至少两组")
        if key not in ("mixed","kruskal") and min(counts.values())<2:
            raise ValueError("每组至少需要两个观测，请检查缺失或单次观测")
        if key in ("welch","welch_anova","games"):
            unique = {name:set() for name in counts}
            for row in rows:
                unique[row[0]].add(float(row[1]))
            if any(len(s)<2 for s in unique.values()):
                raise ValueError("存在零方差组，请检查数值与方法适用性")
        return "   ·   ".join(f"{g}  n={n}" for g,n in list(counts.items())[:6])
    if key in ("factorial","two_post"):
        counts = Counter(tuple(r[:2]) for r in rows)
        if len({r[0] for r in rows})<2 or len({r[1] for r in rows})<2 or len(set(counts.values()))!=1 or min(counts.values())<2:
            raise ValueError("请核对两个因素的水平与重复数，每格至少两次且设计平衡")
        return f"{len(counts)} 个组合 · 每格 {min(counts.values())} 个观测"
    if key in ("fit","dose"):
        xs = {float(r[0]) for r in rows}
        if key=="dose" and (min(xs)<=0 or len(xs)<5):
            raise ValueError("剂量应为正，且至少包含五个不同剂量")
        if key=="fit" and (len(xs)<2 or len(rows)<3):
            raise ValueError("回归需要不同的 X 和至少三个观测")
    return f"有效输入 {len(rows)} 行"


def scaffold(d):
    main = QHBoxLayout(d)
    left = QVBoxLayout()
    main.addLayout(left,4)
    heading = QLabel("分析方法")
    heading.setStyleSheet("font-size:16px;font-weight:600;color:#17675f")
    left.addWidget(heading)
    d.find_method = QLineEdit()
    d.find_method.setPlaceholderText("查找方法 · ANOVA、配对、PCA…")
    d.find_method.setClearButtonEnabled(True)
    left.addWidget(d.find_method)
    d.category = QComboBox()
    left.addWidget(d.category)
    d.catalog = QListWidget()
    d.catalog.setMinimumWidth(232)
    d.catalog.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    d.catalog.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    d.catalog.setStyleSheet("QListWidget{background:#f1f5f8;border:0} QListWidget::item{background:white;border:1px solid #dce5eb;border-radius:6px;padding:10px;margin:3px;color:#294156} QListWidget::item:selected{background:#dcf1ee;border:1px solid #218278;color:#12534e}")
    left.addWidget(d.catalog)
    d.matches = QLabel()
    left.addWidget(d.matches)
    right = QVBoxLayout()
    main.addLayout(right,6)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    fields = QWidget()
    d.form = QFormLayout(fields)
    d.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    d.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    d.profile = QLabel()
    d.bar_title = QLabel()
    from PySide6.QtWidgets import QProgressBar
    d.bars = [QProgressBar() for _ in range(6)]
    for bar in d.bars:
        bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bar.setStyleSheet("QProgressBar{background:#edf2f6;color:#18394a;border:none;border-radius:4px;min-height:21px} QProgressBar::chunk{background:#cae7e4;border-radius:4px}")
    scroll.setWidget(fields)
    right.addWidget(scroll,1)
    d.feedback = QLabel()
    d.feedback.setWordWrap(True)
    d.feedback.setTextFormat(Qt.TextFormat.PlainText)
    right.addWidget(d.feedback)
    d.right = right
    screen = d.screen().availableGeometry()
    d.resize(min(960,screen.width()-50),min(735,screen.height()-80))
    return d.form


def install(d):
    def sync():
        with QSignalBlocker(d.catalog):
            selected = -1
            for i in range(d.catalog.count()):
                if d.catalog.item(i).data(Qt.ItemDataRole.UserRole)==d.method.currentData():
                    selected = i
            d.catalog.setCurrentRow(selected)
            d.run.setEnabled(selected>=0)
            if selected<0:
                d.matches.setText("请选择匹配的方法" if d.catalog.count() else "未找到方法，请调整搜索条件")
            else:
                d.matches.setText(f"{d.catalog.count()} / {d.method.count()}   ·   当前表格格式支持")

    def populate(*_):
        query = d.find_method.text().casefold().strip()
        with QSignalBlocker(d.catalog):
            d.catalog.clear()
            for i in range(d.method.count()):
                key,title = d.method.itemData(i),d.method.itemText(i)
                tag = family(key)
                if d.category.currentIndex()>0 and d.category.currentText()!=tag:
                    continue
                if query not in f"{tag} {key} {title}".casefold():
                    continue
                item = QListWidgetItem(title+"\n"+tag)
                item.setToolTip(title)
                item.setData(Qt.ItemDataRole.UserRole,key)
                d.catalog.addItem(item)
        sync()

    def rebuild(*_):
        profile(d)
        with QSignalBlocker(d.category):
            d.category.clear()
            d.category.addItems(["全部类型",*dict.fromkeys(family(d.method.itemData(i)) for i in range(d.method.count()))])
        d.find_method.clear()
        populate()

    def choose(item):
        if item:
            d.method.setCurrentIndex(d.method.findData(item.data(Qt.ItemDataRole.UserRole)))

    d.catalog.currentItemChanged.connect(choose)
    def reveal(*_):
        if d.catalog.currentRow()<0:
            d.category.setCurrentIndex(0)
            d.find_method.clear()
    d.method.activated.connect(reveal)
    d.find_method.textChanged.connect(populate)
    d.category.currentIndexChanged.connect(populate)
    d.source.currentIndexChanged.connect(rebuild)
    d.method.model().rowsRemoved.connect(rebuild)
    d.method.currentIndexChanged.connect(sync)
    d.check_timer = QTimer(d)
    d.check_timer.setSingleShot(True)
    d.check_timer.timeout.connect(lambda:feedback(d))
    for signal in (d.source.currentIndexChanged,d.method.currentIndexChanged,d.error.currentIndexChanged,
                   d.annotation.currentIndexChanged,d.unit.textChanged,d.name.textChanged,d.confirm.toggled,
                   d.view.currentIndexChanged,d.theme.currentIndexChanged,d.make_graph.toggled):
        signal.connect(lambda *_:schedule(d))
    rebuild()
    feedback(d)


def schedule(d):
    if hasattr(d,"check_timer"):
        d.feedback.setText("正在核对输入…")
        d.check_timer.start(220)


def feedback(d):
    key = d.method.currentData()
    if not key:
        return
    table = d.book.items[d.source.currentData()]
    ok = False
    try:
        info = inspect_input(d,table,key)
        name = d.name.text().strip()
        todo = []
        if not getattr(d,"batch_mode",False) and (not name or len(name)>80 or not name.isprintable()
                or any(k!=d.uid and o["name"].casefold()==name.casefold() for k,o in d.book.items.items())):
            todo.append("请填写唯一的结果名")
        if key!="describe":
            if key!="intervals" and not d.unit.text().strip():
                todo.append("填写实验单位")
            if not d.confirm.isChecked():
                todo.append("确认设计")
        ok = not todo
        status = "输入预检通过" if ok else "待完成 · "+"、".join(todo)
        text = status+"\n"+info[:140]+"   ·   "+d.error.currentText()
        if d.annotation.isEnabled():
            text += "   ·   "+d.annotation.currentText()
    except (ValueError,KeyError,IndexError,TypeError,OverflowError) as exc:
        text = "检查输入 · "+str(exc)[:180]
    d.feedback.setText(text)
    d.feedback.setStyleSheet("padding:10px;border-radius:6px;"+("background:#dff2ec;color:#125c4e" if ok else "background:#fff2df;color:#814610"))
