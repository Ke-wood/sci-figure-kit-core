"""Read installed palettes through the existing isolated Core comparison tool."""
import json
from pathlib import Path

from PySide6.QtCore import Qt, QProcess, QTemporaryDir, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox, QDialog, QLabel, QLineEdit, QVBoxLayout

from analyze import python_path


class PaletteBrowser(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("配色对照")
        self.resize(810, 640)
        box = QVBoxLayout(self)
        self.status = QLabel("正在读取已启用色板…")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.source = QComboBox()
        self.colors = QLineEdit()
        self.colors.setReadOnly(True)
        for widget in (self.status, self.image, self.source, self.colors):
            box.addWidget(widget)
        self.tmp = QTemporaryDir()
        self.worker = QProcess(self)
        self.worker.finished.connect(self.complete)
        self.worker.errorOccurred.connect(self.failed)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.worker.kill)
        self.source.currentIndexChanged.connect(self.select)

    def run(self):
        if not self.tmp.isValid() or not python_path().is_file():
            self.status.setText("无法访问临时目录或 figkit 环境")
            return
        self.out = Path(self.tmp.path())/"preview"
        script = Path(__file__).resolve().parents[1]/"scripts/visual_qc.py"
        self.worker.setWorkingDirectory(self.tmp.path())
        self.worker.start(str(python_path()), [str(script), "--out", str(self.out)])
        self.timer.start(60000)

    def failed(self, *_):
        self.timer.stop()
        self.status.setText("配色读取失败 · "+self.worker.errorString())

    def complete(self, code, exit_status):
        self.timer.stop()
        if code or exit_status != QProcess.ExitStatus.NormalExit:
            error = bytes(self.worker.readAllStandardError()).decode("utf8","replace")
            self.status.setText("无法生成配色对照 · "+(error[-320:] or self.worker.errorString()))
            return
        try:
            data = json.loads((self.out/"palettes.json").read_text("utf8"))
            pixmap = QPixmap(str(self.out/"palettes.png"))
            if pixmap.isNull():
                raise ValueError("缺少预览图")
            self.image.setPixmap(pixmap.scaled(760, 490, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))
            self.status.setText("各色板从上到下为原色、灰度与绿色弱模拟。相同色序已合并，可复制下方色值。"
                                +"\n"+" ".join(data["notes"])[:220])
            for row in data["rows"]:
                self.source.addItem(" + ".join(row["sources"]), " ".join(row["hex"]))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.status.setText("无法读取配色输出 · "+str(exc))

    def select(self, _):
        self.colors.setText(self.source.currentData() or "")

    def done(self, result):
        self.timer.stop()
        if self.worker.state() != QProcess.ProcessState.NotRunning:
            self.worker.kill()
            self.worker.waitForFinished(1500)
        super().done(result)
