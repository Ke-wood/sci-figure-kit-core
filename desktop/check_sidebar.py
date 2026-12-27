"""Explicit online UI check with built-in synthetic data and no user context."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt,QEventLoop,QTimer
from studio import QApplication,Studio


def exercise(index,root):
    w=Studio(root)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    w.show_ai()
    d=w.active
    chat=d.chat
    d.backend.setCurrentIndex(index)
    chat.mode.setCurrentIndex(1)
    d.draft.setPlainText("把当前示例改成柱状图，保留原始点和误差棒。先用一句话说明，再附一行指定格式操作。")
    chat.start()
    client=chat.client
    assert client
    pieces=[]
    client.text.connect(pieces.append)
    loop=QEventLoop()
    client.done.connect(loop.quit)
    QTimer.singleShot(155000,loop.quit)
    loop.exec()
    print(index,len(pieces),"chunks",chat.status.text()[:200],flush=True)
    if len(sys.argv)>1:
        QApplication.processEvents()
        w.grab().scaledToWidth(1130,Qt.TransformationMode.SmoothTransformation).save(
            str(Path(sys.argv[1])/f"p24-chat-{index}.png"))
    if chat.pending:
        assert "@@ACTION" not in chat.log.toPlainText()
        assert chat.mini.isVisible()
        chat.apply_plan(chat.pending)
        assert d.plot.style=="bar" and d.plot.points
        chat.revert()
        assert d.plot.style=="dot"
        print("apply and undo OK",flush=True)
    client.process.waitForFinished(3000)
    d.dirty=False
    w.close()
    return chat.undo_record is None and bool(pieces) and chat.status.text()=="已撤销上次协作修改"


if __name__=="__main__":
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TemporaryDirectory() as root:
        results=[exercise(i,root) for i in range(2)]
        assert all(results),results
