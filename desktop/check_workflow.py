"""Native Qt end-to-end check, including a real isolated statistical run."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import QEventLoop, QTimer, Qt
from studio import QApplication,Studio,QInputDialog,QMessageBox
from analyze import Analyze


def check(root):
    w=Studio(root)
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    w.show()
    doc=w.active
    def capture(name):
        QApplication.processEvents()
        if len(sys.argv)>1:
            w.grab().scaledToWidth(1100,Qt.TransformationMode.SmoothTransformation).save(
                str(Path(sys.argv[1])/("p23-"+name+".png")))
    def configure(dlg):
        dlg.method.setCurrentIndex(dlg.method.findData("welch"))
        dlg.unit.setText("sample")
        dlg.confirm.setChecked(True)
        dlg.annotation.setCurrentIndex(1)
        if len(sys.argv)>1:
            dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            dlg.show()
            QApplication.processEvents()
            dlg.grab().save(str(Path(sys.argv[1])/"p23-analyze.png"))
        dlg.accept()
        return dlg.result()
    with patch.object(Analyze,"exec",configure),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        doc.analyze()
    report=doc.results
    assert doc.running()
    wait=QEventLoop()
    report.refreshed.connect(wait.quit)
    QTimer.singleShot(60000,wait.quit)
    wait.exec()
    assert report.export.isEnabled(),report.message.text()
    assert len(report.tables["Comparisons"])==4
    assert report.tables["Comparisons"][0][2]=="p_holm"
    import zipfile
    archive=Path(root)/"results.zip"
    with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(archive),"")):
        report.save()
    with zipfile.ZipFile(archive) as package:
        assert package.testzip() is None
        assert {"out.pdf","out.svg","out.png","analysis.json","comparisons.csv"} <= set(package.namelist())
    capture("results")
    with patch.object(QInputDialog,"getItem",return_value=(doc.book.items[doc.current]["name"],True)), \
            patch.object(QInputDialog,"getText",return_value=("Comparisons",True)):
        doc.manage("graph")
    assert not doc.plot.external.isNull()
    capture("figure")
    saved=Path(root)/"saved"
    saved.mkdir()
    other=Studio(root)
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        other.new_path(saved,doc.data())
        reopened=other.active.pages[doc.analysis]
        assert reopened.tables==report.tables and reopened.export.isEnabled()
        assert not other.active.pages[doc.current].external.isNull()
        assert other.active.data()==doc.data()
        changed=doc.data()
        changed["objects"][0]["rows"][0][1]="900"
        other.active.populate(changed)
        assert not other.active.pages[doc.analysis].export.isEnabled()
        assert other.active.pages[doc.current].external.isNull()
    doc.table.item(0,1).setText("5")
    assert doc.plot.external.isNull() and not report.export.isEnabled()
    with patch.object(Analyze,"exec",configure),patch.object(QMessageBox,"warning",side_effect=AssertionError):
        doc.analyze(doc.analysis)
    assert doc.running()
    doc.table.item(0,1).setText("7")
    if doc.running():
        wait.exec()
    assert not doc.running()
    assert not report.export.isEnabled() and not report.tables
    assert doc.plot.external.isNull()
    print("OK: Analyze, Holm, linked figure, stale-data protection")


if __name__=="__main__":
    app=QApplication([])
    with TemporaryDirectory() as tmp:
        check(tmp)
