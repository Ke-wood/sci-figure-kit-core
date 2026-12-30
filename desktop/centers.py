"""Separate desktop dialogs. Scientific state is read-only, with local P2 visibility."""
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMessageBox, QPushButton, QScrollArea,
    QVBoxLayout,
)

from mod_inventory import (
    build_inventory, group_catalog, inventory, load_catalog, render_detail,
    search_text, vendor_file,
)

CORE = Path(__file__).resolve().parents[1]
MODS = CORE.parent / "mods" / "mods"
if not MODS.is_dir():
    MODS = CORE / "mods"


def message(layout, text):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    layout.addWidget(label)
    return label


class Settings(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.setWindowTitle("设置 · Figure Studio")
        self.resize(500, 370)
        box = QVBoxLayout(self)
        form = QFormLayout()
        box.addLayout(form)
        self.visibility = []
        for action in host.visibility:
            check = QCheckBox(action.text())
            check.setChecked(action.isChecked())
            self.visibility.append(check)
            form.addRow("可见面板" if len(self.visibility) == 1 else "", check)
        self.font_size = QComboBox()
        self.font_size.addItems(["9","10","11","12","14"])
        self.font_size.setCurrentText(str(host.options.value("font", "10")))
        form.addRow("界面字号 (pt)", self.font_size)
        self.error = QComboBox()
        self.error.addItems(["SD", "SEM"])
        self.error.setCurrentText(host.options.value("error","SD"))
        form.addRow("新数据表默认误差", self.error)
        self.cli = QComboBox()
        self.cli.addItems(["codex", "claude"])
        self.cli.setCurrentText(host.options.value("cli","codex"))
        form.addRow("首选 AI CLI", self.cli)
        self.auto = QCheckBox("停止编辑 3 秒后保存本地项目（含草稿）")
        self.auto.setChecked(host.options.value("autosave",False,type=bool))
        form.addRow("自动保存", self.auto)
        self.guides = QCheckBox("拖动时显示边缘与中心对齐线")
        self.snap = QCheckBox("吸附到边缘或中心（按住 Alt 临时关闭）")
        self.guides.setChecked(host.options.value("editing/guides",True,type=bool))
        self.snap.setChecked(host.options.value("editing/snap",True,type=bool))
        form.addRow("画布编辑",self.guides)
        form.addRow("",self.snap)
        self.session = QCheckBox("重开本机项目、标签页与画布视图")
        self.session.setChecked(host.options.value("session/enabled",True,type=bool))
        form.addRow("启动时", self.session)
        message(box,"默认误差仅用于新表。AI 只在点击发送后调用所选 CLI，可先检查发送内容。")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存设置")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def accept(self):
        host = self.parent()
        host.options.setValue("editing/guides",self.guides.isChecked())
        host.options.setValue("editing/snap",self.snap.isChecked())
        host.options.setValue("autosave", self.auto.isChecked())
        host.options.setValue("session/enabled",self.session.isChecked())
        if not self.session.isChecked():
            host.options.remove("session/openProjects")
        for name, field in (("font",self.font_size), ("error",self.error), ("cli",self.cli)):
            host.options.setValue(name, field.currentText())
        for i, check in enumerate(self.visibility):
            host.options.setValue(f"visible{i}", check.isChecked())
        host.options.sync()
        if host.options.status() != QSettings.Status.NoError:
            QMessageBox.warning(self, "未保存", "请检查设置目录写入权限")
            return
        host.configure()
        super().accept()


class PluginCenter(QDialog):
    def __init__(self, host):
        super().__init__(host)
        self.setWindowTitle("Plugin 管理中心")
        self.resize(490, 310)
        box = QVBoxLayout(self)
        message(box, "桌面插件    /    控制工作台面板和命令")
        for key, spec in host.registry.items():
            row = QHBoxLayout()
            box.addLayout(row)
            check = QCheckBox(spec["title"])
            action = host.toggles[key]
            check.setChecked(action.isChecked())
            check.clicked.connect(action.trigger)
            action.toggled.connect(check.setChecked)
            row.addWidget(check)
            button = QPushButton(spec["command"])
            button.setEnabled(action.isChecked())
            action.toggled.connect(button.setEnabled)
            button.clicked.connect(host.commands[key].trigger)
            button.clicked.connect(self.accept)
            row.addWidget(button)
            message(box, f"{key}    ·    {spec['api']}    ·    {', '.join(spec['fields'])}")
        for issue in host.plugin_issues:
            message(box,issue)
        box.addStretch()
        message(box, "勾选后立即生效。关闭插件会移除其面板和命令，项目数据保留。")


class ModCenter(QDialog):
    def __init__(self, host, root=MODS, state=None):
        super().__init__(host)
        self.setWindowTitle("Mod 管理中心")
        self.resize(720, 590)
        self.root = Path(root)
        box = QVBoxLayout(self)
        self.settings = host.mod_options
        self.task = QComboBox()
        box.addWidget(self.task)
        self.palette_button = QPushButton("比较 Python 与 R 色板 · 灰度与色觉模拟")
        self.palette_button.clicked.connect(self.compare_palettes)
        box.addWidget(self.palette_button)
        self.count = message(box, "")
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索 Mod、版本、路径、工作台能力或替代")
        box.addWidget(self.search)
        self.listing = QListWidget()
        self.listing.setMinimumHeight(120)
        box.addWidget(self.listing)
        self.detail = QLabel("")
        self.detail.setTextFormat(Qt.TextFormat.PlainText)
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        detail_scroll = QScrollArea()
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setWidget(self.detail)
        box.addWidget(detail_scroll, 1)
        alternative_row = QHBoxLayout()
        self.alternative_label = QLabel("重叠替代")
        self.alternative = QComboBox()
        self.alternative_button = QPushButton("打开替代入口")
        self.alternative_button.clicked.connect(self.open_alternative)
        alternative_row.addWidget(self.alternative_label)
        alternative_row.addWidget(self.alternative, 1)
        alternative_row.addWidget(self.alternative_button)
        box.addLayout(alternative_row)
        self.folder = QPushButton("打开模板目录")
        self.folder.clicked.connect(self.open_templates)
        box.addWidget(self.folder)
        self.github = QPushButton("在 GitHub 查看项目")
        self.github.clicked.connect(self.open_repo)
        box.addWidget(self.github)
        self.samples = QPushButton("查看合成数据样图")
        self.samples.clicked.connect(self.preview_examples)
        box.addWidget(self.samples)
        self.local = QCheckBox("在 P2 的 AI 草稿中允许引用")
        box.addWidget(self.local)
        message(box, "仅影响 P2 引用列表。版本与路径来自只读清单和后端记录，不代表运行验证通过；桌面 Plugin 独立配置。")
        self.listing.currentRowChanged.connect(self.select)
        self.search.textChanged.connect(self.filter)
        self.local.clicked.connect(self.update_local)

        self.records = []
        self.records_by_id = {}
        self.rows = []
        try:
            if state is None:
                state_path = vendor_file()
                self.records = build_inventory(self.root, None)
            else:
                state_path = state
                self.records = build_inventory(self.root, state_path)
            self.records_by_id = {record["id"]: record for record in self.records}
            self.rows = [
                (record["id"], record["status"], str(record["env"] or "通用"),
                 record["summary"])
                for record in self.records
            ]
            message(box, str(state_path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            message(box, f"无法读取科研 Mod 记录 · {exc}")
        self.groups, self.hints, self.projects = {}, {}, []
        if (self.root / "_catalog.json").is_file():
            try:
                self.groups, self.hints, self.projects = group_catalog(
                    load_catalog(self.root),
                    set(self.records_by_id),
                )
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                message(box, "无法完整读取任务目录，仍可查看全部清单")
        self.task.addItems([*self.groups, "全部 Mod"])
        if self.projects:
            self.task.addItem("项目推荐")
        self.task.currentIndexChanged.connect(self.filter)
        self.filter()

    def compare_palettes(self):
        from palette_browser import PaletteBrowser
        dialog = PaletteBrowser(self)
        dialog.run()
        dialog.exec()
        dialog.deleteLater()

    def open_repo(self):
        index = self.listing.currentRow()
        if index >= 0 and self.filtered[index] in self.projects:
            QDesktopServices.openUrl(QUrl("https://github.com/"+self.filtered[index][0]))

    def preview_examples(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("模板样图 · 合成数据")
        layout = QVBoxLayout(dialog)
        choices = QComboBox()
        view = QLabel()
        view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(choices)
        layout.addWidget(view)
        def display(index):
            image = QPixmap(str(self.examples[index]))
            view.setPixmap(image.scaled(850, 520, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation))
        choices.currentIndexChanged.connect(display)
        titles = {"groups":"独立组 · 均值及组间差异","paired":"配对 · 个体轨迹与均值差",
                  "box":"Box plot · 黑白","violin":"Violin · 分类色","raincloud":"Raincloud · 柔和色",
                  "intervals":"Interval plot · 来源区间"}
        for path in self.examples:
            choices.addItem(titles.get(path.stem,path.stem))
        dialog.exec()
        dialog.deleteLater()

    def open_templates(self):
        index = self.listing.currentRow()
        if index >= 0 and self.filtered[index][1] != "仅推荐":
            base = self.root / self.filtered[index][0]
            path = base / "templates"
            if not path.is_dir():
                path = base
            if path.is_dir() and path.resolve().is_relative_to(self.root.resolve()):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))

    def open_alternative(self):
        choice = self.alternative.currentData()
        if not isinstance(choice, dict):
            return
        if choice["kind"] == "palette":
            self.compare_palettes()
        elif choice["kind"] == "mod":
            self.show_mod(choice["target"])
        elif choice["kind"] == "workbench":
            self.open_workbench(choice["target"])

    def show_mod(self, mid):
        if mid not in self.records_by_id:
            return
        self.search.clear()
        self.task.setCurrentText("全部 Mod")
        self.filter()
        for index, row in enumerate(self.filtered):
            if row[0] == mid:
                self.listing.setCurrentRow(index)
                self.listing.scrollToItem(self.listing.item(index))
                break

    def open_workbench(self, target):
        if target == "palette":
            self.compare_palettes()
            return
        host = self.parent()
        hint = None
        if target in ("analyze", "intervals"):
            active = getattr(host, "active", None)
            callback = getattr(active, "analyze", None)
            if target == "intervals":
                hint = "Analyze · 选择 Interval plot · Mod results"
        elif target == "graph":
            callback = getattr(host, "open_graph", None) or getattr(host, "gallery", None)
        else:
            return
        if not callable(callback):
            QMessageBox.information(self, "入口不可用", "当前工作台尚未就绪。")
            return
        self.accept()
        def launch():
            if hint:
                try:
                    host.statusBar().showMessage(hint, 6000)
                except AttributeError:
                    pass
            callback()
        QTimer.singleShot(0, launch)

    def filter(self):
        self.listing.clear()
        query = self.search.text().strip().casefold()
        task = self.task.currentText()
        self.palette_button.setVisible(task == "配色" and not query)
        ids = self.groups.get(task, [])
        if query:
            def searchable(row):
                text = " ".join(row) + " " + self.hints.get(row[0], "")
                record = self.records_by_id.get(row[0])
                return text + (" " + search_text(record) if record else "")
            self.filtered = [row for row in self.rows + self.projects
                             if query in searchable(row).casefold()]
        elif task == "项目推荐":
            self.filtered = self.projects
        elif ids:
            self.filtered = [r for mid in ids for r in self.rows if r[0]==mid]
        else:
            self.filtered = self.rows
        for mid, status, env, summary in self.filtered:
            hint = summary.split("\n")[0] if status == "仅推荐" else self.hints.get(mid,"")
            self.listing.addItem(f"{mid}    ·    {env}    ·    {status}    {hint}")
        scope = "跨任务搜索" if query else task
        self.count.setText(f"{scope}    /    {len(self.filtered)} 项    ·    共 {len(self.rows)} 项 Mod 清单")
        self.listing.setCurrentRow(0 if self.filtered else -1)
        self.select(self.listing.currentRow())

    def select(self, index):
        mid, status, _, summary = self.filtered[index] if index >= 0 else ("","","","")
        record = self.records_by_id.get(mid)
        base = self.root / mid if mid and status != "仅推荐" else None
        templates = base / "templates" if base else None
        available = bool(base and base.is_dir())
        self.folder.setText("打开模板目录" if templates and templates.is_dir() else "打开 Mod 目录")
        self.folder.setEnabled(available)
        self.folder.setVisible(status != "仅推荐")
        self.local.setVisible(status != "仅推荐")
        self.github.setVisible(status == "仅推荐")
        if record:
            self.examples = [
                Path(path)
                for path in record.get("examples", ())
                if Path(path).resolve().is_relative_to(self.root.resolve())
            ]
        else:
            self.examples = sorted(
                path for path in (base / "examples").glob("*.png")
                if path.resolve().is_relative_to(self.root.resolve())
            ) if base and (base / "examples").is_dir() else []
        self.samples.setVisible(bool(self.examples))
        if record:
            self.detail.setText(render_detail(record))
        else:
            names = sorted(p.name for p in templates.iterdir()
                           if p.is_file()) if templates and templates.is_dir() else []
            self.detail.setText(summary + ("\n模板 · " + " / ".join(names) if names else ""))
        alternatives = record.get("alternatives", ()) if record else ()
        self.alternative.clear()
        for item in alternatives:
            self.alternative.addItem(item["label"], item)
            self.alternative.setItemData(
                self.alternative.count() - 1,
                item["detail"],
                Qt.ItemDataRole.ToolTipRole,
            )
        show_alternatives = bool(alternatives)
        self.alternative_label.setVisible(show_alternatives)
        self.alternative.setVisible(show_alternatives)
        self.alternative_button.setVisible(show_alternatives)
        self.alternative_button.setEnabled(show_alternatives)
        self.local.setEnabled(status == "已装载")
        self.local.setChecked(status == "已装载" and self.settings.value(mid,True,type=bool))

    def update_local(self, on):
        mid = self.filtered[self.listing.currentRow()][0]
        self.settings.setValue(mid, on)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            QMessageBox.warning(self, "未保存", "请检查 Mod 偏好目录权限")
        self.parent().set_mods(self.rows)
