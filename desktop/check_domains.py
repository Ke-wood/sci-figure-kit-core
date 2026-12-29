"""Drive each installed domain template through Qt and verify its archive."""
from check_canvas import QApplication,Studio,TemporaryDirectory,Path,sys,Qt
from domain_analysis import Domain,TOOLS
from PySide6.QtTest import QTest
from time import monotonic
from zipfile import ZipFile
import shutil


if __name__=="__main__":
    app = QApplication([])
    failures = []
    dest = Path(sys.argv[1])
    dest.mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp:
        w = Studio(tmp)
        dlg = Domain(w)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dlg.show()
        for i,key in enumerate(TOOLS):
            dlg.method.setCurrentIndex(i)
            dlg.example()
            start = monotonic()
            while dlg.proc and monotonic()-start<185:
                QTest.qWait(40)
            if not dlg.save.isEnabled():
                failures.append((key,dlg.info.text()))
                continue
            path = dest/(key+".zip")
            dlg.bundle(path)
            with ZipFile(path) as archive:
                for ext in ("png","pdf","svg"):
                    assert len(archive.read("results/figure."+ext))>1000
                assert archive.read("manifest.json") and archive.read("input.csv")
            shutil.copyfile(Path(dlg.tmp.name)/"results"/"figure.png",dest/(key+".png"))
            print("OK",key,flush=True)
            dlg.start(b"bad header","invalid")
            assert not dlg.save.isEnabled()
        dlg.reject()
        w.active.dirty=False
        w.close()
    assert not failures,failures
