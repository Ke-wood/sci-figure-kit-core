"""Re-render the same category graph candidates with a common linear Y axis."""
from copy import deepcopy
import json
from pathlib import Path
import sys


def draw(root):
    from graph_worker import render
    from matplotlib.ticker import MaxNLocator
    styles = json.loads((root/"styles.json").read_text("utf8"))
    bounds = [render(root,deepcopy(s),probe="compare") for s in styles]
    if any(x!=bounds[0][0] for x,y in bounds):
        raise ValueError("分类轴不一致，无法统一比较")
    ticks = list(map(float,MaxNLocator(nbins=5).tick_values(
        min(y[0] for x,y in bounds),max(y[1] for x,y in bounds))))
    shared = (ticks[0],ticks[-1],ticks)
    for i,style in enumerate(styles):
        render(root,style,shared=shared,preview=lambda:False)
        (root/"preview.png").replace(root/f"common-{i}.png")
    return ticks


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    try:
        print(json.dumps(dict(ticks=draw(Path.cwd()))))
    except Exception as exc:
        print(json.dumps(dict(error=str(exc)[:250])))
    sys.exit()

from shutil import copyfile
from tempfile import TemporaryDirectory
from PySide6.QtCore import QProcess,QTimer
from PySide6.QtGui import QPixmap
from analyze import python_path


class Shared:
    def __init__(self,window):
        self.window = window
        self.original = [p for _,_,p in window.panes]
        self.images = []
        self.temp = None
        self.proc = QProcess(window)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.error)
        self.timeout = QTimer(window,singleShot=True,interval=120000)
        self.timeout.timeout.connect(self.proc.kill)
        window.finished.connect(self.stop)

    def stop(self,*_):
        self.timeout.stop()
        self.proc.blockSignals(True)
        self.proc.kill()
        self.proc.waitForFinished(3000)
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def toggle(self,on):
        w = self.window
        d = w.ui
        if not on or self.images:
            w.panes = [(a,v,p) for (a,v,_),p in zip(w.panes,self.images if on else self.original)]
            w.caption.setText("统一 Y 轴 · 仅比较，采用后沿用原轴" if on else "独立轴范围 · 双击局部放大")
            w.scale()
            return
        try:
            if not w.stamp or w.stamp!=d.worker.current() or w.epoch!=d.worker.epoch:
                raise ValueError("来源已变化，请重新比较")
            self.temp = TemporaryDirectory()
            root = Path(self.temp.name)
            doc = d.panel.doc
            obj = doc.book.items[d.uid]
            src = obj["source"]
            analysis = doc.book.items[src]
            if "plan" in analysis:
                for name in ("request.json","data.csv","settings.json","analysis.json","comparisons.csv","estimates.csv"):
                    copyfile(Path(doc.pages[src].tmp.name)/name,root/name)
            else:
                groups,issue = doc.book.result(src)
                if issue:
                    raise ValueError(issue)
                data = dict(groups=groups,error=analysis["error"],points=obj["points"],chart=obj["style"])
                (root/"description.json").write_text(json.dumps(data),"utf8")
            styles = [dict(d.panel.layers.obj["appearance"],fine=fine) for _,fine,_ in d.pins.values()]
            (root/"styles.json").write_text(json.dumps(styles),"utf8")
            w.common.setEnabled(False)
            w.caption.setText("正在统一轴范围和刻度…")
            self.proc.setWorkingDirectory(str(root))
            self.timeout.start()
            self.proc.start(str(python_path()),["-I","-X","utf8",str(Path(__file__).resolve())])
        except (ValueError,OSError) as exc:
            self.fail(str(exc))

    def error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.fail("绘图环境不可用")

    def fail(self,message):
        self.window.common.setEnabled(True)
        self.window.common.setChecked(False)
        self.window.caption.setText(message)
        self.timeout.stop()
        if self.temp:
            self.temp.cleanup()
            self.temp = None

    def finished(self,code,*_):
        self.timeout.stop()
        try:
            state = json.loads(bytes(self.proc.readAllStandardOutput()).splitlines()[-1])
            if code or "error" in state:
                raise ValueError(state.get("error","统一轴预览失败"))
            images = [QPixmap(str(Path(self.temp.name)/f"common-{i}.png")) for i in range(len(self.original))]
            if any(p.isNull() for p in images):
                raise ValueError("候选图渲染不完整")
            self.images = images
            self.ticks = state["ticks"]
            self.temp.cleanup()
            self.temp = None
            self.window.common.setEnabled(True)
            self.toggle(True)
        except (ValueError,KeyError,IndexError,OSError) as exc:
            self.fail(str(exc) or "统一轴绘制超时")
