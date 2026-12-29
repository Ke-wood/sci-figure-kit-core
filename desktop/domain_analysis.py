"""Allowlisted local scientific extensions, with explicit input and versioned exports."""
import csv
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys

TOOLS = {
    "tox_response": ("mixture-tox","Dose response · LC50","dose,affected,total","剂量须为正，独立二项计数，响应随剂量递增。"),
    "ecology_diversity": ("ssdtools","Alpha diversity","sample,taxon,count","样本内分类单元计数。重采样区间仅反映样本内不确定性。"),
    "network_profile": ("network-tox","Weighted network","source,target,weight","本地无向网络。阈值敏感性不代表置信区间。"),
    "prediction_audit": ("rms","External validation · DCA","outcome,probability","独立验证集的 0/1 结局与固定预测概率，不重新拟合。")
}


def sample(key):
    rows = {
        "tox_response":[(.25,1,40),(.5,5,40),(1,12,40),(2,19,40),(4,31,40),(8,36,40),(16,39,40)],
        "ecology_diversity":[(s,t,c) for s,counts in zip("ABC",[(30,40,10,6),(66,10,3,4),(25,25,25,25)])
                             for t,c in zip(["Alpha","Beta","Gamma","Delta"],counts)],
        "network_profile":[("A","B",.8),("A","C",.72),("B","C",.95),("C","D",.23),
                           ("D","E",.66),("E","F",.85),("D","F",.74),("A","F",.12)],
        "prediction_audit":[(int((i*37)%101 < 5+10*(i%10)),(i%10+.5)/10) for i in range(240)]
    }
    return encode(TOOLS[key][2].split(","),rows[key])


def encode(columns,rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(columns)
    writer.writerows(rows)
    return buf.getvalue().encode("utf8")


def root():
    core = Path(__file__).resolve().parents[1]
    tree = core.parent/"mods"/"mods"
    return tree if tree.is_dir() else core/"mods"


def execute(key,folder):
    mid,title,fields,_ = TOOLS[key]
    entry = root()/mid/"templates"/(key+".py")
    if not entry.is_file():
        raise ValueError("请同步 Mods 仓库，缺少 "+entry.name)
    src = folder/"input.csv"
    dst = folder/"results"
    runpy.run_path(str(entry))["run"](src,dst)
    for fmt in ("png","pdf","svg"):
        if not (dst/("figure."+fmt)).stat().st_size:
            raise ValueError("导出文件不完整")
    manifest = dict(method=key,mod=mid,columns=fields,template_sha256=hashlib.sha256(entry.read_bytes()).hexdigest(),
                    source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),python=sys.version.split()[0])
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2),"utf8")


if __name__=="__main__":
    execute(sys.argv[1],Path.cwd())
else:
    from tempfile import TemporaryDirectory
    import zipfile
    from PySide6.QtCore import Qt,QProcess,QTimer
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (QDialog,QLabel,QHBoxLayout,QVBoxLayout,QPushButton,
                                   QComboBox,QFileDialog,QMessageBox,QScrollArea)
    from analyze import python_path
    from sheet_formats import headers


    class Domain(QDialog):
        def __init__(self,host):
            super().__init__(host)
            self.setWindowTitle("领域分析 · 本地独立计算")
            self.resize(950,780)
            self.doc = host.active
            self.tmp = None
            self.proc = None
            main = QVBoxLayout(self)
            self.method = QComboBox()
            for key,(mid,title,_,_) in TOOLS.items():
                self.method.addItem(title+"  /  "+mid,key)
            main.addWidget(self.method)
            self.tip = QLabel()
            self.tip.setWordWrap(True)
            main.addWidget(self.tip)
            row = QHBoxLayout()
            main.addLayout(row)
            self.buttons = []
            for text,fn in (("当前表格",self.table),("打开 CSV…",self.open),("合成示例",self.example)):
                btn = QPushButton(text)
                btn.clicked.connect(fn)
                row.addWidget(btn)
                self.buttons.append(btn)
            self.save = QPushButton("导出数据、结果与三种图形…")
            self.save.clicked.connect(self.export)
            row.addWidget(self.save)
            self.info = QLabel()
            self.info.setWordWrap(True)
            self.info.setTextFormat(Qt.TextFormat.PlainText)
            main.addWidget(self.info)
            area = QScrollArea()
            self.image = QLabel()
            area.setWidget(self.image)
            area.setAlignment(Qt.AlignmentFlag.AlignCenter)
            main.addWidget(area)
            self.method.currentIndexChanged.connect(self.reset)
            self.reset()

        def reset(self):
            _,_,cols,tip = TOOLS[self.method.currentData()]
            self.tip.setText(tip+"\n列顺序与名称须为 "+cols+"。本窗口使用独立快照，关闭前请导出。")
            self.info.clear()
            self.save.setEnabled(False)
            self.image.clear()

        def table(self):
            doc = self.doc
            item = doc.book.items[doc.book.lineage(doc.current)[0]]
            if item["kind"]!="table":
                self.info.setText("请在项目树选中来源表")
                return
            self.start(encode(headers(item),[r for r in item["rows"] if any(str(v).strip() for v in r)]),item["name"])

        def example(self):
            self.start(sample(self.method.currentData()),"合成示例")

        def open(self):
            path,_ = QFileDialog.getOpenFileName(self,"读取数据","","CSV (*.csv)")
            if path:
                try:
                    self.start(Path(path).read_bytes(),Path(path).name)
                except OSError as exc:
                    self.info.setText(str(exc))

        def start(self,raw,name):
            if self.proc:
                return
            self.reset()
            key = self.method.currentData()
            try:
                header = next(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
                if header!=TOOLS[key][2].split(","):
                    raise ValueError("请检查列顺序与名称")
                if self.tmp:
                    self.tmp.cleanup()
                self.tmp = TemporaryDirectory()
                folder = Path(self.tmp.name)
                (folder/"input.csv").write_bytes(raw)
                (folder/"source.txt").write_text(name,"utf8")
            except (OSError,StopIteration,ValueError,csv.Error) as exc:
                self.info.setText(str(exc) or "数据为空")
                return
            self.info.setText(name+" · 正在计算…")
            for w in self.buttons+[self.method]:
                w.setEnabled(False)
            p = self.proc = QProcess(self)
            p.setWorkingDirectory(str(folder))
            p.finished.connect(lambda code,*_:self.finish(p,code))
            p.errorOccurred.connect(lambda err:self.finish(p,1) if err==QProcess.ProcessError.FailedToStart else None)
            p.start(str(python_path()),["-I","-X","utf8",str(Path(__file__).resolve()),key])
            QTimer.singleShot(180000,p,lambda:p.kill() if self.proc is p else None)

        def finish(self,p,code):
            if self.proc is not p:
                return
            self.proc = None
            for w in self.buttons+[self.method]:
                w.setEnabled(True)
            p.deleteLater()
            folder = Path(self.tmp.name)
            img = QPixmap(str(folder/"results"/"figure.png")) if not code else QPixmap()
            if img.isNull():
                self.info.setText(bytes(p.readAllStandardError()).decode("utf8","replace")[-450:] or "未完成，请检查 Python 环境和输入")
                return
            self.image.setPixmap(img.scaled(890,600,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            self.image.adjustSize()
            self.info.setText((folder/"source.txt").read_text("utf8")+" · 已完成，导出包包含输入数据")
            self.save.setEnabled(True)

        def export(self):
            path,_ = QFileDialog.getSaveFileName(self,"另存为新文件",self.method.currentData()+".zip","ZIP (*.zip)")
            if path:
                try:
                    self.bundle(Path(path))
                except OSError as exc:
                    QMessageBox.warning(self,"导出失败",str(exc))

        def bundle(self,path):
            if not self.save.isEnabled():
                raise ValueError("结果尚未就绪")
            folder = Path(self.tmp.name)
            with zipfile.ZipFile(path,"x",compression=zipfile.ZIP_DEFLATED) as z:
                for f in folder.rglob("*"):
                    if f.is_file():
                        z.write(f,f.relative_to(folder))

        def done(self,code):
            if self.proc:
                self.proc.kill()
                if self.proc:
                    self.proc.waitForFinished(3000)
            if self.tmp:
                self.tmp.cleanup()
            super().done(code)
