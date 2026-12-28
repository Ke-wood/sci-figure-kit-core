"""Create a downstream analysis using a local gene set collection."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFileDialog,QFormLayout,
                               QLabel,QMessageBox,QPushButton)
from pathways import parse_gmt,LIMIT


class PathwayDialog(QDialog):
    def __init__(self,doc,source,previous=None):
        super().__init__(doc.tabs)
        self.setWindowTitle("GO / KEGG · Gene set enrichment")
        self.setMinimumWidth(490)
        self.source = source
        self.rows = doc.pages[source].tables["Features"]
        info = previous["pathway"] if previous else {}
        self.gmt = info.get("gmt","")
        form = QFormLayout(self)
        label = QLabel(doc.book.items[source]["name"])
        label.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow("差异结果",label)
        self.library = QComboBox()
        self.library.addItems(["GO","KEGG","Custom"])
        self.library.setCurrentText(info.get("library","GO"))
        form.addRow("基因集类型",self.library)
        self.mode = QComboBox()
        self.mode.addItem("Over-representation · BH","ora")
        self.mode.addItem("Preranked GSEA · 1,000 permutations","gsea")
        if previous:
            self.mode.setCurrentIndex(self.mode.findData(previous["method"]))
            self.mode.setEnabled(False)
        form.addRow("分析方法",self.mode)
        self.direction = QComboBox()
        self.direction.addItems(["Both","Up","Down"])
        self.direction.setCurrentText(info.get("direction","Both"))
        form.addRow("入选方向",self.direction)
        load = QPushButton("选择本地 GMT…")
        load.clicked.connect(self.choose)
        form.addRow("注释文件",load)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.status)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.direction.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def choose(self):
        filename,_ = QFileDialog.getOpenFileName(self,"基因集 · UTF-8","","Gene sets (*.gmt *.txt)")
        if not filename:
            return
        try:
            with Path(filename).open("rb") as f:
                raw = f.read(LIMIT+1)
            if len(raw)>LIMIT:
                raise ValueError("文件超过 5 MiB，请拆分为独立功能库")
            text = raw.decode("utf-8-sig")
            parse_gmt(text)
            self.gmt = text
            self.refresh()
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,"无法读取 GMT",str(exc))

    def refresh(self):
        ora = self.mode.currentData()=="ora"
        self.direction.setEnabled(ora)
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setEnabled(False)
        note = "按原始 ID 精确匹配，请核对物种、命名体系和版本。GMT 内容将随项目及结果包保存。"
        if not self.gmt:
            self.status.setText(note+"\n每行依次为集合名、描述、成员 ID，用 Tab 分隔。")
            return
        try:
            sets = parse_gmt(self.gmt)
        except ValueError as exc:
            self.status.setText(str(exc))
            return
        keys = self.rows[0]
        features = [dict(zip(keys,row)) for row in self.rows[1:]]
        genes = {t["label"] for t in features if t["status"]=="tested" or
                 (not ora and t["status"]=="independent_filter" and t["statistic"] is not None)}
        matches = [genes.intersection(s) for s in sets.values()]
        valid = [s for s in matches if 0<len(s)<len(genes) and (ora or 15<=len(s)<=500)]
        note += f"\n匹配特征 {len(set().union(*matches))}/{len(genes)} · 可检验集合 {len(valid)}/{len(sets)}"
        if ora:
            direction = self.direction.currentText()
            selected = [t for t in features if t["direction"] in ("Up","Down") and direction in ("Both",t["direction"])]
            note += f"\nBH q < 0.05 且 |log2FC| ≥ 1 · 入选 {len(selected)} · 全部已检验特征作背景"
            ok.setEnabled(bool(valid) and 0<len(selected)<len(genes))
        else:
            note += "\n不按显著性筛选。按 Wald、moderated t 或带符号的 √F 降序。集合大小 15–500。"
            ok.setEnabled(bool(valid))
        self.status.setText(note)

    def plan(self):
        method = self.mode.currentData()
        info = dict(upstream=self.source,library=self.library.currentText(),gmt=self.gmt,
                    direction=self.direction.currentText() if method=="ora" else "Both")
        return dict(method=method,pathway=info,annotation="none",unit="feature",
                    interval="95% CI" if method=="ora" else "Permutation FDR")
