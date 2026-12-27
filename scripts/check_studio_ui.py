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
            app.toggles["compare"].invoke()
            app.fields["annotation"].set("共享字母")
            app.go.invoke()
            deadline = time.time()+60
            while not app.image and not errors and time.time()<deadline:
                win.update()
                time.sleep(.05)
            assert not errors and app.image and not app.export.instate(["disabled"]), errors
            assert "校正 P" in app.results.get("1.0","end")
            first = (app.project/"comparisons.csv").read_bytes()
            app.toggles["mono"].invoke()
            app.fields["annotation"].set("显著括号")
            app.go.invoke()
            deadline = time.time()+60
            while not app.image and not errors and time.time()<deadline:
                win.update()
                time.sleep(.05)
            assert not errors and "复用" in app.status.get(), errors
            assert first==(app.project/"comparisons.csv").read_bytes()
            with patch.object(st.filedialog,"askdirectory",return_value=tmp), patch.object(st.messagebox,"askyesno",return_value=False):
                app.export.invoke()
            project = next(Path(tmp).glob("projects/*/project.json"))
            report=next(project.parent.glob("*.html")).read_text("utf8")
            assert "校正 P" in report and "统计结果与诊断" in report
            with patch.object(st.filedialog,"askopenfilename",return_value=str(project)):
                app.reopen()
            assert app.rows==st.sd.parse(st.DEMO) and app.export.instate(["disabled"])
            assert app.fields["annotation"].get()=="显著括号" and app.fields["compare"].get()
            app.load(st.sd.parse("group,value_mean,value_sd\nA,1,0.5"),"summary")
            assert app.fields["error"].get()=="SD" and app.fields["spread"].get()=="value_sd"
            assert not app.fields["compare"].get() and app.toggles["compare"].instate(["disabled"])
            def wait_until(predicate):
                limit=time.time()+90
                while not predicate() and not errors and time.time()<limit:
                    win.update()
                    time.sleep(.05)
                assert not errors and predicate(), errors

            app.load(st.sd.parse("id,x,y\n1,A,1\n2,A,2\n3,A,4\n2,B,4\n1,B,5\n3,B,5"),"paired",
                     dict(chart="dot",design="paired",x="x",y="y",subject="id",compare=True))
            app.suggest_button.invoke()
            wait_until(lambda: not app.suggest_button.instate(["disabled"]))
            assert "可用图型" in app.results.get("1.0","end")
            app.go.invoke()
            wait_until(lambda:bool(app.image))
            assert "配对 t" in app.results.get("1.0","end")
            with patch.object(st.policy,"profile_path",return_value=Path(tmp)/"prefs.json"):
                app.remember()
                assert "subject" not in st.policy.load_defaults()
                app.reset_defaults()
                assert not st.policy.load_defaults()
            app.load(st.sd.parse("x,g,y\nA,K,1\nA,K,2\nB,K,4\nB,K,6\nA,L,3\nA,L,4\nB,L,4\nB,L,8"),
                     "factorial",dict(chart="heat",design="factorial",x="x",y="y",group="g",independent=True))
            app.go.invoke()
            wait_until(lambda:bool(app.image))
            assert "偏 η²" in app.results.get("1.0","end")
            print("Recommendation / defaults / paired / factorial / heatmap OK")
            print("Welch / annotation reuse / Excel / preview / export / reopen / SD mapping OK")
    finally:
        app.close()


if __name__=="__main__":
    run()
