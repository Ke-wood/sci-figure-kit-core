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
    graph=doc.current
    with patch.object(QInputDialog,"getItem",return_value=(doc.book.items[doc.analysis]["name"],True)), \
            patch.object(QInputDialog,"getText",return_value=("Adjusted",True)):
        doc.manage("adjustment")
    follow=doc.pages[doc.current]
    assert len(follow.rows)==4
    for r,original in zip(follow.rows[1:],report.tables["Comparisons"][1:]):
        assert abs(float(r[-1])-float(original[2]))<1e-12
    doc.correct.setCurrentIndex(2)
    follow.tabs.setCurrentIndex(1)
    capture("adjusted")
    adjustment=doc.current
    doc.tabs.setCurrentWidget(doc.pages[graph])
    saved=Path(root)/"saved"
    saved.mkdir()
    other=Studio(root)
    with patch("analyze.Report.start",side_effect=AssertionError("recomputed")):
        other.new_path(saved,doc.data())
        reopened=other.active.pages[doc.analysis]
        assert reopened.tables==report.tables and reopened.export.isEnabled()
        assert other.active.pages[adjustment].rows==follow.rows
        assert not other.active.pages[doc.current].external.isNull()
        assert other.active.data()==doc.data()
        changed=doc.data()
        changed["objects"][0]["rows"][0][1]="900"
        other.active.populate(changed)
        assert not other.active.pages[adjustment].rows
        assert not other.active.pages[doc.analysis].export.isEnabled()
        assert other.active.pages[doc.current].external.isNull()
        other.active.mark()
        other.save()
        before = other.active.data()
        from versions import Versions
        browser = Versions(other)
        assert browser.report is None
        browser.version.setCurrentIndex(1)
        assert browser.report.tables==report.tables
        previous=Path(root)/"previous.zip"
        with patch("analyze.QFileDialog.getSaveFileName",return_value=(str(previous),"")):
            browser.report.save()
        with zipfile.ZipFile(archive) as a,zipfile.ZipFile(previous) as b:
            assert all(a.read(f)==b.read(f) for f in a.namelist())
        if len(sys.argv)>1:
            browser.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            browser.show()
            QApplication.processEvents()
            browser.grab().scaledToWidth(900,Qt.TransformationMode.SmoothTransformation).save(
                str(Path(sys.argv[1])/"p23-history.png"))
        browser.close()
        assert other.active.data()==before and not other.active.dirty
    doc.table.item(0,1).setText("5")
    assert not follow.rows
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
