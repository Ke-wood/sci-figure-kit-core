"""Compare three renders of the same frozen data without changing the active graph."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def build(root):
    from graph_worker import render
    from press import PROFILES
    from shutil import copyfile
    initial = (root/"appearance.json").read_text("utf8")
    for key,entry in PROFILES.items():
        style = json.loads(initial)
        style["grid"] = entry["grid"]
        style.setdefault("fine",{})["press"] = dict(profile=key,smart=True,legend="auto")
        render(root,style,preview=lambda:False)
        copyfile(root/"preview.png",root/(key+".png"))
        print(key,flush=True)


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    build(Path.cwd()/"0")
else:
    from PySide6.QtCore import Qt,QProcess,QTimer
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QDialog,QLabel,QPushButton,QGridLayout
    from analyze import python_path
    from layout_job import inputs
    from press import PROFILES

    class Gallery(QDialog):
        def __init__(self,control,folder):
            super().__init__(control)
            self.setWindowTitle("出版主题 · 当前图形对比")
            self.root = folder/"0"
            self.choice = None
            self.cards = {}
            grid = QGridLayout(self)
            self.message = QLabel("正在读取当前图的数据与样式…")
            self.message.setWordWrap(True)
            self.message.setTextFormat(Qt.TextFormat.PlainText)
            grid.addWidget(self.message,0,0,1,3)
            width = min(360,max(210,int(self.screen().availableGeometry().width()*.29)))
            for i,(key,entry) in enumerate(PROFILES.items()):
                label = QLabel("正在预览…")
                label.setFixedSize(width,int(width*.87))
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setStyleSheet("background: white; color: #445561; border: 1px solid #d8e0e6")
                button = QPushButton(entry["name"])
                button.setEnabled(False)
                button.clicked.connect(lambda checked=False,k=key:self.select(k))
                self.cards[key] = label,button
                grid.addWidget(label,1,i)
                grid.addWidget(button,2,i)
            self.proc = QProcess(self)
            self.proc.setWorkingDirectory(str(folder))
            self.proc.readyReadStandardOutput.connect(self.receive)
            self.proc.finished.connect(self.completed)
            self.proc.errorOccurred.connect(lambda *_:self.message.setText("主题预览不可用，请检查绘图环境"))
            self.proc.start(str(python_path()),["-I","-X","utf8","-u",str(Path(__file__).resolve())])
            QTimer.singleShot(120000,self,self.timeout)

        def timeout(self):
            if self.proc.state()!=QProcess.ProcessState.NotRunning:
                self.proc.kill()

        def receive(self):
            while self.proc.canReadLine():
                key = bytes(self.proc.readLine()).decode("utf8","replace").strip()
                if key not in self.cards:
                    continue
                label,button = self.cards[key]
                pic = QPixmap(str(self.root/(key+".png")))
                if not pic.isNull():
                    ratio = label.devicePixelRatioF()
                    scaled = pic.scaled(label.size()*ratio,Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
                    scaled.setDevicePixelRatio(ratio)
                    label.setPixmap(scaled)
                    button.setEnabled(True)

        def completed(self,code,*_):
            self.receive()
            if code:
                error = bytes(self.proc.readAllStandardError()).decode("utf8","replace").strip().splitlines()
                self.message.setText(error[-1] if error else "无法生成预览")
            else:
                self.message.setText("选择主题应用到当前图，关闭窗口保留原样。手动出版参数优先。")

        def select(self,key):
            self.choice = key
            self.accept()

        def done(self,code):
            if self.proc.state()!=QProcess.ProcessState.NotRunning:
                self.proc.kill()
                self.proc.waitForFinished(2500)
            super().done(code)


    def compare(control):
        doc = control.fine.panel.doc
        uid = doc.current
        source = doc.book.items[uid]["source"]
        token = doc.pages[uid].render_key
        with TemporaryDirectory() as tmp:
            try:
                inputs(doc,{"panels":[{"graph":uid}]},Path(tmp))
            except (OSError,ValueError) as exc:
                control.hint.setText(str(exc))
                return
            dialog = Gallery(control,Path(tmp))
            if dialog.exec() and doc.current==uid and doc.book.items[uid]["source"]==source:
                if token!=doc.pages[uid].render_key:
                    control.hint.setText("来源或样式已变动，请重新预览")
                else:
                    index = control.profile.findData(dialog.choice)
                    if control.profile.currentIndex()==index:
                        control.select()
                    else:
                        control.profile.setCurrentIndex(index)
            dialog.deleteLater()
