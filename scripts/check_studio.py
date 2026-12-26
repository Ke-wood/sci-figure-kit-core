"""Verify the desktop and CLI project contract without external data."""
import tempfile
from pathlib import Path
import csv
import studio_data as sd

rows = sd.parse("组别,读数\n甲,1\n甲,3\n乙,2\n乙,4")
options = dict(x="组别", y="读数", group="", chart="dot", error="SEM", independent=True)


def run():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def make(data, **kw):
            with tempfile.TemporaryDirectory(dir=root) as scratch:
                p = sd.preview(data,dict(options,**kw),scratch)
                return sd.save(p,root)
        a = make(rows)
        assert sd.reopen(a)==(rows,options)
        assert sd.suggest(["group","v_mean","v_sd"])["error"]=="SD"
        assert (a/"analysis.json").is_file()
        assert (a/"project.json").is_file()
        for ext in ("png","pdf","svg"):
            assert (a/("out."+ext)).stat().st_size > 1000
        estimates = list(csv.DictReader((a/"estimates.csv").read_text("utf-8-sig").splitlines()))
        assert float(estimates[0]["lower"]) == 1 and float(estimates[0]["upper"]) == 3
        before = (a/"out.pdf").read_bytes()
        b = make(rows, chart="bar", mono=True, single=True)
        assert (a/"estimates.csv").read_bytes()==(b/"estimates.csv").read_bytes()
        assert (a/"out.pdf").read_bytes()==before
        sd.wb.edit_cell({},str(a),0,"读数","7")
        assert sd.reopen(a)[0][1][1]=="7"
        sd.wb.revert({},str(a))
        assert sd.reopen(a)[0]==rows
        (a/"settings.json").write_text("{}",encoding="utf8")
        report,_ = sd.wb.write_report({},str(a))
        assert "data:image/" not in Path(report).read_text("utf8")
        line = sd.parse("组别,读数,SD,n\n0,5,1.25,4\n1,3,1,3")
        c = make(line, chart="line",spread="SD",n="n",error="SD",independent=False)
        assert "3.75" in (c/"estimates.csv").read_text("utf-8-sig")
        fit = make(sd.parse("组别,读数\n0,2\n1,3\n2,3\n3,6"),chart="fit")
        assert len((fit/"estimates.csv").read_text("utf-8-sig").splitlines())==101
        assert "95% CI" in (fit/"out.svg").read_text("utf8")
        for data,opts in [(rows,dict(independent=False)),(line,dict(spread="SD",error="95% CI")),
                          (rows,dict(chart="fit"))]:
            try:
                make(data, **opts)
            except ValueError:
                continue
            raise AssertionError(opts)
        print("Studio OK: 4 charts, estimates, editable vectors, fresh revisions, edit/revert, 3 rejections")


if __name__ == "__main__":
    run()
