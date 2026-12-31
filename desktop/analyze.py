"""Explicit statistical runs. No interpreter or path comes from a project."""
import csv
import json
import os
from pathlib import Path
import tempfile
import zipfile

from PySide6.QtCore import QAbstractTableModel,QModelIndex,Qt, QProcess, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,QComboBox,QDialog,QFormLayout,QLabel,QLineEdit,QMessageBox,
    QPlainTextEdit,QPushButton,QTabWidget,QVBoxLayout,QWidget,QFileDialog,
    QTableView,QTableWidget,QTableWidgetItem,QApplication,
)
from methods import METHODS,COMPARE,prepare_input,MATCHED,RANK,TEMPLATES,PAIR_EFFECTS,GROUP_EFFECTS,VIEWS,THEMES
from methods import DOWNSTREAM,MODEL_SCRIPTS
from model_options import ADVANCED,defaults as default_options
from pathways import PATHWAYS
from methods import MATRIX_METHODS,TABULAR,EXPRESSION,expression_groups
from sheet_formats import layout,headers,descriptive
from receipts import pack, restore, FILES

WORKER = Path(__file__).with_name("analysis_worker.py").resolve()


def python_path():
    root = Path(os.getenv("SCI_FIG_ROOT") or "D:/app")
    return Path(os.getenv("SCI_FIG_PYTHON") or root/"envs/figkit/Scripts/python.exe")


def label(text=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    return widget


class FeatureModel(QAbstractTableModel):
    """Expose large expression results without creating a widget item per cell."""
    def __init__(self,rows,parent):
        super().__init__(parent)
        self.rows = rows

    def rowCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)-1

    def columnCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows[0])

    def headerData(self,section,orientation,role):
        if role==Qt.ItemDataRole.DisplayRole:
            return self.rows[0][section] if orientation==Qt.Orientation.Horizontal else str(section+1)

    def data(self,index,role):
        if index.isValid() and role in (Qt.ItemDataRole.DisplayRole,Qt.ItemDataRole.ToolTipRole):
            v = self.rows[index.row()+1][index.column()]
            if v is None:
                return "—"
            if role==Qt.ItemDataRole.DisplayRole and isinstance(v,float):
                return f"{v:.5g}"
            return str(v)


class Analyze(QDialog):
    def __init__(self,doc,uid=None):
        super().__init__(doc.tabs)
        self.setWindowTitle("Analyze   ·   分析数据表")
        self.setMinimumWidth(490)
        self.book = doc.book
        self.uid = uid
        source = doc.book.lineage(doc.current)[0]
        import method_browser
        form = method_browser.scaffold(self)
        self.source = QComboBox()
        for key,item in self.book.items.items():
            if item["kind"]=="table" and item.get("layout")!="SampleInfo":
                self.source.addItem(item["name"],key)
        self.source.setCurrentIndex(max(0,self.source.findData(source)))
        form.addRow("来源表",self.source)
        self.details = label()
        form.addRow(self.details)
        self.method = QComboBox()
        form.addRow("分析方法",self.method)
        self.notes = label()
        form.addRow(self.notes)
        self.variables = None
        self.fields = QPushButton("Model variables…")
        self.fields.clicked.connect(self.choose_fields)
        form.addRow(self.fields)
        self.model_button = QPushButton("Model options · 分类、交互与验证…")
        self.model_button.clicked.connect(self.choose_options)
        form.addRow(self.model_button)
        self.design = None
        self.preferred_sheet = None
        self.design_button = QPushButton("SampleInfo · Design / Contrast…")
        self.design_button.clicked.connect(self.configure_design)
        form.addRow(self.design_button)
        self.view = QComboBox()
        self.theme = QComboBox()
        for key,title in VIEWS.items():
            self.view.addItem(title,key)
        for key,title in THEMES.items():
            self.theme.addItem(title,key)
        form.addRow("图型",self.view)
        form.addRow("配色",self.theme)
        self.figure_note = label()
        form.addRow(self.figure_note)
        self.view.currentIndexChanged.connect(self.describe_view)
        self.error = QComboBox()
        form.addRow("误差与区间",self.error)
        self.annotation = QComboBox()
        for title,key in [("无","none"),("Holm · 字母","letters"),("Holm · 括号","brackets")]:
            self.annotation.addItem(title,key)
        form.addRow("显著性标注",self.annotation)
        self.unit = QLineEdit()
        self.unit.setPlaceholderText("填写独立实验单位，如独立样本")
        form.addRow("实验单位",self.unit)
        self.confirm = QCheckBox()
        form.addRow(self.confirm)
        self.name = QLineEdit()
        form.addRow("结果名称",self.name)
        self.make_graph = QCheckBox("同时创建关联图形")
        form.addRow(self.make_graph)
        form.addRow(self.profile)
        form.addRow(self.bar_title)
        for bar in self.bars:
            form.addRow(bar)
        self.run = QPushButton("运行分析")
        self.right.addWidget(self.run)
        self.run.clicked.connect(self.accept)
        self.source.currentIndexChanged.connect(self.update_source)
        self.method.currentIndexChanged.connect(self.update_method)
        self.update_source()
        self.error.setCurrentText(doc.default_error)
        if uid:
            obj = self.book.items[uid]
            plan = obj["plan"]
            self.source.setEnabled(False)
            self.method.setCurrentIndex(self.method.findData(plan["method"]))
            if "variables" in plan:
                self.variables = plan["variables"]
                self.model_options = plan.get("options")
                self.show_fields()
            if "design" in plan:
                self.design = plan["design"]
                self.update_method()
            self.name.setText(obj["name"])
            self.unit.setText(plan["unit"])
            self.annotation.setCurrentIndex(self.annotation.findData(plan["annotation"]))
            self.error.setCurrentText(plan["interval"])
            self.view.setCurrentIndex(self.view.findData(plan.get("view","points")))
            self.theme.setCurrentIndex(self.theme.findData(plan.get("theme","color")))

        method_browser.install(self)

    def describe_view(self):
        note = "空心菱形为均值，误差线为 95% t CI。"
        if self.view.currentData() in ("box","raincloud"):
            note += "箱体为四分位区间，横线为中位数，须线按 1.5 × IQR。"
        if self.view.currentData() in ("violin","raincloud"):
            note += "每组 n < 5 时省略密度轮廓。"
        self.figure_note.setText(note)

    def show_fields(self):
        from method_browser import schedule
        schedule(self)
        from model_fields import ROLES
        roles = ROLES[self.method.currentData()]
        first,second,*other = self.variables
        self.notes.setText(METHODS[self.method.currentData()][2]+"\n"+
                           f"{roles[0]} = {first}    {roles[1]} = {second}\n{roles[2]} = "+(", ".join(other) or "—"))

        key = self.method.currentData()
        if key in ADVANCED:
            source = self.book.items[self.source.currentData()]
            self.model_button.setEnabled(set(self.variables)<=set(headers(source)[1:]))
            if self.model_options is None:
                self.model_options = default_options(self.book.items[self.source.currentData()],key,self.variables)
            cfg = self.model_options
            info = [f"{k} → {v}" for k,v in cfg["references"].items()]
            info.extend(" × ".join(pair) for pair in cfg["interactions"])
            if cfg["robust"]:
                info.append("Robust SE")
            if key=="logistic":
                folds = cfg.get("folds",0)
                info.append((f"{folds}-fold" if folds else "In-sample")+" · Bootstrap "+str(cfg.get("reps",500)))
            if info:
                self.notes.setText(self.notes.text()+"\n参照与选项 · "+" / ".join(info))

    def choose_options(self):
        from options_dialog import Options
        dialog = Options(self,self.book.items[self.source.currentData()],self.method.currentData(),
                         self.variables,self.model_options)
        if dialog.exec():
            self.model_options = dialog.config()
            self.show_fields()
            self.confirm.setChecked(False)
        dialog.deleteLater()

    def choose_fields(self):
        from model_fields import Fields
        names = headers(self.book.items[self.source.currentData()])[1:]
        dialog = Fields(self,self.method.currentData(),names,self.variables)
        if dialog.exec():
            if self.variables!=dialog.columns:
                self.model_options = None
            self.variables = dialog.columns
            self.show_fields()
            self.confirm.setChecked(False)
        dialog.deleteLater()

    def configure_design(self):
        from contrast_dialog import ContrastDialog
        dialog = ContrastDialog(self)
        if dialog.exec():
            self.design = dialog.result_spec
            name = self.name.text()
            self.update_method()
            self.name.setText(name)
        dialog.deleteLater()

    def update_source(self):
        self.design = None
        table = self.book.items[self.source.currentData()]
        kind = layout(table)
        self.details.setText(kind+"   ·   "+"  /  ".join(headers(table))[:100])
        self.method.clear()
        for key,(title,kinds,_) in METHODS.items():
            if key not in DOWNSTREAM and kind in kinds and not (self.uid and key=="describe"):
                self.method.addItem(title,key)
        self.update_method()

    def update_method(self):
        from method_browser import schedule
        schedule(self)
        key = self.method.currentData()
        if not key:
            return
        self.variables = None
        self.model_options = None
        self.form.setRowVisible(self.model_button,key in ADVANCED)
        self.model_button.setEnabled(False)
        self.form.setRowVisible(self.fields,key in MODEL_SCRIPTS)
        basic = key=="describe"
        note = METHODS[key][2]
        self.form.setRowVisible(self.design_button,key in EXPRESSION)
        if key in EXPRESSION and self.design:
            from sample_design import formula
            note += "\n"+self.book.items[self.design["sheet"]]["name"]+" · "+formula(self.design["weights"])
            note += "\n固定效应 · Group"+"".join(" + "+k for k in self.design.get("adjust",[]))
        elif key in EXPRESSION:
            try:
                ref,case = expression_groups(headers(self.book.items[self.source.currentData()]))
                note += f"  {case} vs {ref}，正值表示 {case} 上调。"
            except ValueError:
                note += "  请点击 Design / Contrast 关联 SampleInfo，或使用两组 Group:Sample 列名。"
        self.notes.setText(note)
        for widget in (self.view,self.theme,self.figure_note):
            self.form.setRowVisible(widget,key in GROUP_EFFECTS)
        self.describe_view()
        self.make_graph.setChecked(not self.make_graph.isEnabled() or key in TEMPLATES)
        self.make_graph.setVisible(not self.uid)
        self.error.clear()
        self.error.addItems(["SD","SEM","IQR"] if basic else ["IQR"] if key in RANK else
                            ["QL F-test"] if key=="edger" else ["Source bounds"] if key=="intervals" else ["Branch support"] if key=="cluster" else
                            ["95% CI"] if key in ("fit","dose")+TEMPLATES else ["SD","SEM","95% CI"])
        self.annotation.setEnabled(key in COMPARE)
        self.form.setRowVisible(self.annotation,key in COMPARE)
        self.form.setRowVisible(self.unit,key!="intervals")
        self.annotation.setCurrentIndex(0)
        self.unit.setEnabled(not basic and key!="intervals")
        self.confirm.setChecked(False)
        self.confirm.setVisible(not basic)
        self.confirm.setText("确认各行采用相同量纲和区间定义" if key=="intervals" else
                             "确认输入已标准化并取 log2，两组样本独立" if key=="limma_log" else
                             "确认输入为原始整数 counts，两组生物学重复独立，比较方向正确" if key in EXPRESSION else
                             "确认包含全部检验项，输入为未校正 p 值" if key=="volcano" else
                             "确认研究相互独立，效应方向和 SE 尺度一致" if key=="forest" else
                             "确认背景一致，已包含全部待检验的集合" if key=="enrich" else
                             "确认首列为唯一 ID，每行一个独立样本，变量无缺测" if key in MATRIX_METHODS or key in MODEL_SCRIPTS else
                             "确认每行一个独立实验单位，空格代表缺测，已评估缺测机制" if key=="mixed" else
                             "确认每行是同一实验单位的完整配对，各行独立" if key in MATCHED
                             else "确认每个数值为独立观测，已处理技术重复")
        if key in EXPRESSION and self.design:
            scale = "标准化 log2" if key=="limma_log" else "原始整数 counts"
            unit = "受试者内完整配对" if "Subject" in self.design.get("adjust",[]) else "样本独立"
            self.confirm.setText(f"确认{scale}、{unit}、对比方向及控制项")
        if not self.uid:
            base = self.method.currentText()
            used = {v["name"].casefold() for v in self.book.items.values()}
            i = 1
            while f"{base} {i}".casefold() in used:
                i += 1
            self.name.setText(f"{base} {i}")

    def build_plan(self,preview=False):
        key = self.method.currentData()
        error = self.error.currentText()
        unit = "原表区间" if key=="intervals" else self.unit.text().strip()
        if not preview and key=="intervals" and not self.confirm.isChecked():
            raise ValueError("请核对来源表的量纲和区间定义")
        if not preview and (not unit or not self.confirm.isChecked()):
            raise ValueError("请填写实验单位并确认设计")
        plan = dict(method=key,unit=unit or 'preview',annotation=self.annotation.currentData(),
                    interval=error)
        if key in GROUP_EFFECTS:
            plan.update(view=self.view.currentData(),theme=self.theme.currentData())
        if key in EXPRESSION and self.design:
            plan["design"] = self.design
        if key in MODEL_SCRIPTS:
            if not self.variables:
                raise ValueError("先点击 Model variables 选择变量")
            plan["variables"] = self.variables
            if self.model_options is not None:
                plan["options"] = self.model_options
        return plan

    def accept(self):
        key = self.method.currentData()
        src = self.source.currentData()
        table = self.book.items[src]
        try:
            error = self.error.currentText()
            if key=="describe":
                descriptive(table)
                self.target = self.book.create("analysis",self.name.text(),src,error)
            else:
                plan = self.build_plan()
                prepare_input(table,plan,items=self.book.items)
                if not python_path().is_file():
                    raise ValueError("未找到 figkit，请检查 SCI_FIG_ROOT 或 SCI_FIG_PYTHON")
                if getattr(self,"batch_mode",False):
                    if "design" not in plan:
                        raise ValueError("请先配置 SampleInfo 和模型")
                    self.batch_plan = plan
                else:
                    self.target = self.book.analysis(src,self.name.text(),plan,self.uid)
        except ValueError as exc:
            QMessageBox.warning(self,"不能运行",str(exc))
            return
        super().accept()


def cleanup_worker(tmp,attempt=0):
    """A just-killed Windows process can retain its working directory briefly."""
    try:
        tmp.cleanup()
    except PermissionError as exc:
        if getattr(exc,"winerror",None) not in (5,32) or attempt>=5:
            import warnings
            warnings.warn(f"分析临时目录清理失败 · {exc}",RuntimeWarning)
            return
        QTimer.singleShot(100*(2**attempt),lambda:cleanup_worker(tmp,attempt+1))


class Report(QWidget):
    refreshed = Signal()

    def __init__(self):
        super().__init__()
        box = QVBoxLayout(self)
        self.path = label()
        self.path.setObjectName("heading")
        box.addWidget(self.path)
        self.message = label("待计算 · 请在右侧确认参数并运行")
        box.addWidget(self.message)
        self.tabs = QTabWidget()
        box.addWidget(self.tabs)
        self.export = QPushButton("导出结果包 · 包含输入数据、图形、统计表和参数")
        self.export.setEnabled(False)
        self.export.clicked.connect(self.save)
        box.addWidget(self.export)
        self.image = QPixmap()
        self.token = None
        self.job = None
        self.tmp = None
        self.tables = {}
        self.snapshot = None

    def bind(self, path, token):
        self.path.setText(path)
        if self.token != token:
            self.token = token
            self.clear("来源或参数已变化，请重新运行" if self.job or self.tmp else "待计算 · 请在右侧确认参数并运行")

    def clear(self,message):
        self.snapshot = None
        self.message.setText(message)
        self.image = QPixmap()
        self.export.setEnabled(False)
        while self.tabs.count():
            item = self.tabs.widget(0)
            self.tabs.removeTab(0)
            item.deleteLater()
        self.tables.clear()
        self.tmp = None

    def reopen(self,record,table,plan,parent=None,items=None):
        tmp = tempfile.TemporaryDirectory()
        try:
            root = Path(tmp.name)
            restore(record,prepare_input(table,plan,parent,items),table["id"],root)
            self.read(root)
            self.tmp = tmp
            self.snapshot = record
            self.export.setEnabled(True)
            self.message.setText("已保存结果 · "+self.message.text())
        except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,RecursionError,csv.Error) as exc:
            self.clear(f"结果不可用，请重新运行 · {exc}")
            tmp.cleanup()

    def start(self,request,source):
        if self.job is not None:
            return
        self.clear("分析中…")
        token = self.token
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        (root/"request.json").write_text(json.dumps(request,ensure_ascii=False),encoding="utf8")
        proc = self.job = QProcess(self)
        proc.setWorkingDirectory(tmp.name)
        timer = QTimer(proc)
        timer.setSingleShot(True)
        timer.timeout.connect(proc.kill)

        def finish(code,status):
            if self.job is not proc:
                return
            timer.stop()
            self.job = None
            proc.deleteLater()
            if self.token != token:
                cleanup_worker(tmp)
                self.refreshed.emit()
                return
            try:
                if code or status!=QProcess.ExitStatus.NormalExit:
                    err = bytes(proc.readAllStandardError()).decode("utf8","replace")[-700:]
                    raise ValueError(err or "后端未能启动、异常退出或已超时")
                self.read(root)
                self.snapshot = pack(root,source)
                self.tmp = tmp
                self.export.setEnabled(True)
            except (OSError,ValueError,KeyError,TypeError,csv.Error) as exc:
                self.clear("分析未完成 · "+str(exc))
                cleanup_worker(tmp)
            self.refreshed.emit()
        proc.finished.connect(finish)
        proc.errorOccurred.connect(lambda e:finish(-1,None) if e==QProcess.ProcessError.FailedToStart else None)
        timer.start(240000)
        proc.start(str(python_path()),["-I","-X","utf8",str(WORKER)])
        self.refreshed.emit()

    def add_table(self,title,rows):
        if len(rows)<2:
            return
        if title=="Comparisons":
            order = [rows[0].index(k) for k in ["first","second","p_holm","p","difference","lower95","upper95","df"]]
            if "se" in rows[0]:
                order.append(rows[0].index("se"))
            rows = [[r[j] for j in order] for r in rows]
        page = QWidget()
        box = QVBoxLayout(page)
        if title in ("Features","Terms","Running ES","Regions","Intersection","Diagnostics","Residuals","Curves","Predictions","Survival","Scores"):
            grid = QTableView()
            grid.setModel(FeatureModel(rows,grid))
            grid.setColumnWidth(0,155)
            grid.setColumnWidth(len(rows[0])-1,160)
        else:
            grid = self.small_table(rows)
        grid.setAlternatingRowColors(True)
        box.addWidget(grid)
        self.add_copy(box,rows)
        self.tabs.addTab(page,title)
        self.tables[title] = rows

    @staticmethod
    def small_table(rows):
        grid = QTableWidget(len(rows)-1,len(rows[0]))
        grid.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        grid.setHorizontalHeaderLabels(rows[0])
        widths = [grid.fontMetrics().horizontalAdvance(k)+26 for k in rows[0]]
        for i,row in enumerate(rows[1:]):
            for j,value in enumerate(row):
                shown = "—" if value is None else str(value)
                if not (j==1 and row[0] in ("mask","focus")) and rows[0][j] not in ("first","second","series","x","term","Metric","id","left","right","label","group","Sample","Variable","Variables","Group","Batch","Subject","status","Feature","Coefficient","Field","Reference"):
                    try:
                        shown = f"{float(value):.5g}"
                    except (TypeError,ValueError):
                        pass
                item = QTableWidgetItem(shown)
                item.setToolTip(str(value))
                grid.setItem(i,j,item)
                widths[j] = max(widths[j],grid.fontMetrics().horizontalAdvance(shown)+20)
        for j,width in enumerate(widths):
            grid.setColumnWidth(j,min(width,235))
        return grid

    @staticmethod
    def add_copy(box,rows):
        copy = QPushButton("复制结果表")
        def copy_table():
            def safe(value):
                s = "" if value is None else str(value)
                try:
                    float(s)
                    return s
                except ValueError:
                    return ("'" if s.lstrip().startswith(("=","+","-","@")) else "") + s.replace("\t"," ").replace("\n"," ")
            QApplication.clipboard().setText("\n".join("\t".join(map(safe,row)) for row in rows))
        copy.clicked.connect(copy_table)
        box.addWidget(copy)

    def read(self,root):
        audit = json.loads((root/"analysis.json").read_text("utf8"))
        plan = audit["desktop_plan"]
        self.image = QPixmap(str(root/"out.png"))
        if self.image.isNull():
            raise ValueError("图形生成失败")
        for record in audit["diagnostics"]:
            for field,title in [("anova","ANOVA"),("effective_doses","ED"),("rank_test","Rank test")]:
                if record.get(field):
                    rows = record[field]
                    if field=="anova" and plan["method"]=="mixed":
                        title = "Wald test"
                    self.add_table(title,[list(rows[0])]+[list(r.values()) for r in rows])
            if record.get("model"):
                self.add_table("Model",[list(record["model"]),list(record["model"].values())])
            if "slope" in record:
                self.add_table("Regression",[["Metric","Estimate"]]+[[k,v] for k,v in record.items()])
        comparison_title = ("Post hoc" if plan["method"] in GROUP_EFFECTS else
                            "Paired differences" if plan["method"] in PAIR_EFFECTS else "Comparisons")
        if plan["method"] in TABULAR:
            from matrix_tables import tables
            for name,rows in tables(audit["template_result"]).items():
                self.add_table(name,rows)
        else:
            for filename,title in [("estimates","Estimates"),("comparisons",comparison_title)]:
                with (root/(filename+".csv")).open(encoding="utf-8-sig",newline="") as f:
                    self.add_table(title,list(csv.reader(f)))
        details = QPlainTextEdit()
        details.setReadOnly(True)
        if plan["method"] in EXPRESSION:
            # The complete feature list remains in Features and the exported audit.
            audit = dict(audit,template_result={k:v for k,v in audit["template_result"].items() if k!="items"})
        if plan["method"] in DOWNSTREAM:
            audit = dict(audit,desktop_plan={k:v for k,v in plan.items() if k!="pathway"},
                         template_result=audit["template_result"]["summary"])
        details.setPlainText(json.dumps(audit,indent=2,ensure_ascii=False))
        self.tabs.addTab(details,"Audit" if "Diagnostics" in self.tables else "Diagnostics")
        self.message.setText(METHODS[plan["method"]][0]+"   ·   "+plan["unit"]+"   ·   "+audit["interval"]+
            ("\n双侧比较 · p_holm 已校正，差值 95% CI 未校正。" if audit["comparison"] else
             "\n"+METHODS[plan["method"]][2])+("\n"+audit["caution"] if audit.get("caution") else ""))

    def save_figure(self,rendered=None):
        if not self.tmp or not self.snapshot:
            return
        self.export_file(self,rendered or self.tmp)

    @staticmethod
    def export_file(parent,folder):
        filename,selected = QFileDialog.getSaveFileName(
            parent,"导出图形","figure","SVG (*.svg);;PDF (*.pdf);;PNG (*.png)")
        if not filename:
            return
        path = Path(filename)
        if not path.suffix:
            path = path.with_suffix("."+selected.split()[0].lower())
        ext = path.suffix.lower()
        if ext not in (".pdf",".svg",".png"):
            QMessageBox.warning(parent,"无法导出","请使用 PDF、SVG 或 PNG 扩展名")
            return
        try:
            content = (Path(folder.name)/("out"+ext)).read_bytes()
            with path.open("xb") as stream:
                stream.write(content)
        except OSError as exc:
            QMessageBox.warning(parent,"请另选新文件名",str(exc))

    def save(self,checked=False,*,rendered=None):
        filename,_ = QFileDialog.getSaveFileName(self,"保存结果包","results.zip","ZIP (*.zip)")
        if filename and self.tmp:
            try:
                with zipfile.ZipFile(filename,"x",zipfile.ZIP_DEFLATED) as archive:
                    for name in FILES:
                        root = rendered if rendered and name.startswith("out.") else self.tmp
                        archive.write(Path(root.name)/name,name)
                    if rendered:
                        archive.write(Path(rendered.name)/"appearance.json","appearance.json")
                        shown = Path(rendered.name)/"display_intervals.csv"
                        if shown.is_file():
                            archive.write(shown,shown.name)
                    audit = json.loads((Path(self.tmp.name)/"analysis.json").read_text("utf8"))
                    if audit["desktop_plan"]["method"] in TABULAR:
                        method = audit["desktop_plan"]["method"]
                        if method in MODEL_SCRIPTS:
                            directory = MODEL_SCRIPTS[method]
                        elif method=="joint":
                            directory = "contrasts"
                        elif method=="expr_qc":
                            from expression_qc import quality_report
                            directory = "quality"
                            archive.writestr("quality/Report.txt",quality_report(audit["template_result"]).encode("utf-8-sig"))
                        else:
                            directory = ("pathways" if method in PATHWAYS else "expression" if method in EXPRESSION
                                         else "matrix" if method in MATRIX_METHODS else "evidence")
                        import io
                        from matrix_tables import tables
                        for name,rows in tables(audit["template_result"]).items():
                            buffer = io.StringIO()
                            csv.writer(buffer).writerows(rows)
                            archive.writestr(directory+"/"+name+".csv",buffer.getvalue().encode("utf-8-sig"))
            except OSError as exc:
                QMessageBox.warning(self,"请另选新文件名",str(exc))
