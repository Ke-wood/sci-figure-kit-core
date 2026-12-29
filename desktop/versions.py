"""Browse saved outputs without replacing the live document or running an analysis."""
from datetime import datetime

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QComboBox, QDialog, QFormLayout, QVBoxLayout, QLabel
from analyze import Report, label
from followup import Followup
from methods import upstream_ids
from projects import load_snapshot, NAME


def differences(saved, current):
    """Align exact series and group names, never positional or nearest-X matches."""
    if not saved or not current or saved[0]!=current[0]:
        return []
    columns = saved[0]
    if "Group" in columns and "median" in columns:
        keys,metric = ["Group"],"median"
    elif {"x","mean"} <= set(columns):
        keys,metric = [k for k in ("series","x") if k in columns],"mean"
    else:
        return []
    def index(rows):
        result = {}
        for row in rows[1:]:
            key = tuple(str(row[columns.index(k)]) for k in keys)
            if key in result:
                raise ValueError("估计表的来源键不唯一")
            result[key] = str(row[columns.index(metric)])
        return result
    left,right = index(saved),index(current)
    output = [[*keys, "保存时 "+metric,"当前 "+metric,"当前 − 保存时"]]
    for key in dict.fromkeys([*left,*right]):
        before,after = left.get(key),right.get(key)
        diff = str(float(after)-float(before)) if before is not None and after is not None else "—"
        output.append([*key,before or "—",after or "—",diff])
    return output


class Versions(QDialog):
    def __init__(self,host):
        super().__init__(host)
        self.setWindowTitle("已保存的分析结果 · 只读")
        self.resize(910,620)
        self.doc = host.active
        self.report = None
        self.body = QVBoxLayout(self)
        form = QFormLayout()
        self.body.addLayout(form)
        self.version = QComboBox()
        self.analysis = QComboBox()
        form.addRow("项目版本",self.version)
        form.addRow("推断分析",self.analysis)
        self.status = label()
        self.body.addWidget(self.status)
        root = self.doc.folder
        current = root/NAME
        data,revision,_ = load_snapshot(current)
        if revision!=self.doc.revision:
            raise ValueError("磁盘版本已更改，请先另存当前修改并重新打开磁盘版本")
        self.identity = data["id"]
        self.version.addItem("当前磁盘版  ·  "+revision[:12],current)
        history = root/"history"
        if history.resolve()!=history:
            raise ValueError("历史目录不可重定向")
        for f in sorted(history.glob("*.json"),key=lambda x:x.stat().st_mtime,reverse=True):
            stamp = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            self.version.addItem(f"{stamp} 被替换  ·  {f.stem[:12]}",f)
        self.version.currentIndexChanged.connect(self.load)
        self.analysis.currentIndexChanged.connect(self.show_result)
        self.load()

    def reset(self):
        if self.report:
            self.body.removeWidget(self.report)
            self.report.hide()
            self.report.deleteLater()
            self.report = None

    def load(self):
        self.reset()
        preferred = self.analysis.currentData() or self.doc.analysis
        with QSignalBlocker(self.analysis):
            self.analysis.clear()
            try:
                path = self.version.currentData()
                obj,digest,_ = load_snapshot(path)
                if obj["id"]!=self.identity or (self.version.currentIndex()>0 and path.stem!=digest):
                    raise ValueError("版本校验失败或不属于当前项目")
                self.items = {item["id"]:item for item in obj["data"].get("objects",[])}
                for key,item in self.items.items():
                    if "snapshot" in item:
                        self.analysis.addItem(item["name"],key)
                self.analysis.setCurrentIndex(max(0,self.analysis.findData(preferred)))
            except (ValueError,OSError) as exc:
                self.status.setText(str(exc))
                return
        self.show_result()

    def show_result(self):
        self.reset()
        uid = self.analysis.currentData()
        if not uid:
            self.status.setText("此版本没有已保存的推断结果，可切换至其他版本。")
            return
        obj = self.items[uid]
        table = self.items[obj["source"]]
        report = self.report = Report()
        self.body.addWidget(report)
        report.path.setText(table["name"]+" → "+obj["name"])
        parents = {}
        for key in upstream_ids(obj["plan"]):
            upstream = self.items[key]
            if "snapshot" in upstream:
                parents[key] = Report()
                parents[key].reopen(upstream["snapshot"],table,upstream["plan"],items=self.items)
        parent = parents if "joint" in obj["plan"] else next(iter(parents.values()),None)
        report.reopen(obj["snapshot"],table,obj["plan"],parent,self.items)
        for parent in parents.values():
            parent.deleteLater()
        if not report.snapshot:
            self.status.setText("结果未通过校验，禁止导出")
            return
        graph = QLabel()
        graph.setPixmap(report.image.scaled(800,340,Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
        graph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        report.tabs.addTab(graph,"Figure")
        for item in self.items.values():
            if item["kind"]=="adjustment" and item["source"]==uid:
                child = Followup()
                child.display(item["name"],report.tables.get("Comparisons"),item["correction"])
                report.tabs.addTab(child,item["name"])
        live = self.doc.book.items.get(uid)
        active = self.doc.pages.get(uid)
        if not live or live.get("source")!=obj["source"] or live.get("plan")!=obj["plan"]:
            self.status.setText("当前项目无相同来源和参数的分析，仅显示保存时的结果。")
        elif not isinstance(active,Report) or not active.snapshot:
            self.status.setText("当前分析待重算。仍可查看并导出所选版本。")
        elif active.snapshot["sha256"]==report.snapshot["sha256"]:
            self.status.setText("与编辑区结果包一致。查看和导出均不改变编辑区。")
        else:
            try:
                rows = differences(report.tables["Estimates"],active.tables["Estimates"])
                if not rows:
                    raise ValueError("估计表结构不同")
                report.add_table("版本差值",rows)
                self.status.setText("按相同组或相同 X 对齐，缺项记为 —。数值差仅用于核对版本。")
            except (ValueError,IndexError,KeyError) as exc:
                self.status.setText("无法对照当前版本 · "+str(exc))
