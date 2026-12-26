"""Optional Windows test with a hidden Tk window and the local Excel layer."""
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
import studio as st

sys.path.insert(1, str(Path(__file__).resolve().parents[2]/"p1-libs/table"))
import openpyxl


def run():
    win = tk.Tk()
    win.withdraw()
    app = st.Studio(win)
    errors = []
    win.report_callback_exception = lambda cls, exc, tb: errors.append(exc)
    try:
        with tempfile.TemporaryDirectory() as tmp, patch.object(st.messagebox,"showerror",side_effect=AssertionError):
            path = Path(tmp)/"试验.xlsx"
            book = openpyxl.Workbook()
            for row in st.sd.parse(st.DEMO):
                book.active.append(row)
            book.save(path)
            with patch.object(st.filedialog,"askopenfilename",return_value=str(path)):
                app.browse()
            assert app.rows == st.sd.parse(st.DEMO)
            assert len(app.grid.get_children()) == 12
            app.fields["independent"].set(True)
            app.go.invoke()
            deadline = time.time()+60
            while not app.image and not errors and time.time()<deadline:
                win.update()
                time.sleep(.05)
            assert not errors and app.image and not app.export.instate(["disabled"]), errors
            with patch.object(st.filedialog,"askdirectory",return_value=tmp), patch.object(st.messagebox,"askyesno",return_value=False):
                app.export.invoke()
            project = next(Path(tmp).glob("projects/*/project.json"))
            with patch.object(st.filedialog,"askopenfilename",return_value=str(project)):
                app.reopen()
            assert app.rows==st.sd.parse(st.DEMO) and app.export.instate(["disabled"])
            app.load(st.sd.parse("group,value_mean,value_sd\nA,1,0.5"),"summary")
            assert app.fields["error"].get()=="SD" and app.fields["spread"].get()=="value_sd"
            print("Excel / preview / export / reopen / SD mapping OK")
    finally:
        app.close()


if __name__=="__main__":
    run()
