"""Table import, immutable preview and versioned export shared by Studio and CLI."""
import csv
import io
import json
import re
from pathlib import Path
import shutil
import sys
import tempfile
from uuid import uuid4
import workbench as wb

HERE = Path(__file__).resolve().parent


def validated(rows):
    rows = [["" if v is None else str(v) for v in row] for row in rows
            if any(v is not None and str(v).strip() for v in row)]
    if len(rows) < 2:
        raise ValueError("需要表头和至少一条观测")
    head = rows[0] = [c.strip() for c in rows[0]]
    if len(head) < 2 or len(set(head)) != len(head) or not all(head):
        raise ValueError("请提供两列以上、非空且唯一的列名")
    for i, row in enumerate(rows, 1):
        if len(row) != len(head):
            raise ValueError(f"第 {i} 行有 {len(row)} 列，表头有 {len(head)} 列")
    return rows


def spread_type(name):
    token = re.split(r"[\s._-]+",name.strip().upper())[-1]
    return {"SD":"SD","SEM":"SEM","标准差":"SD","标准误":"SEM"}.get(token)


def suggest(names):
    errors = [c for c in names if spread_type(c)]
    means = [c for c in names if re.split(r"[\s._-]+",c.lower())[-1] in ("mean","均值","平均值")]
    ns = [c for c in names if c.lower() in ("n","样本量")]
    if len(errors)==len(means)==1:
        axes = [c for c in names if c not in errors+means+ns]
        if axes:
            return dict(x=axes[0],y=means[0],spread=errors[0],error=spread_type(errors[0]),
                        n=ns[0] if len(ns)==1 else "")
    return {}


def parse(text):
    first = next((s for s in text.splitlines() if s.strip()), "")
    delim = max((",", "\t", ";"),key=lambda sep:len(next(csv.reader([first],delimiter=sep))))
    return validated(csv.reader(io.StringIO(text), delimiter=delim, strict=True))


def open_table(path):
    path = Path(path)
    if path.suffix.lower()==".xlsx":
        layer = HERE.parents[1]/"p1-libs/table"
        if layer.is_dir() and str(layer) not in sys.path:
            sys.path.insert(0, str(layer))
        try:
            import openpyxl
            import defusedxml
        except ImportError:
            raise ValueError("缺 Excel 组件，请从工作表复制并粘贴，或另存 CSV")
        book = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
        try:
            rows = []
            for row in book.active.rows:
                if any(c.data_type in ("f","e") for c in row):
                    raise ValueError("含公式或错误值，请在表格软件中复核并复制为数值")
                rows.append([c.value for c in row])
            return validated(rows), book.active.title
        finally:
            book.close()
    text, enc, *_ = wb.sniff_bytes(str(path))
    if "(replace)" in enc:
        raise ValueError("无法无损识别编码，请另存为 UTF-8")
    return parse(text), enc


def reopen(project):
    root = Path(project).resolve()
    meta = wb.load_project(str(root))
    data = meta.get("data") or {}
    name = data.get("working") or data.get("source")
    if not name or Path(name).name != name or ":" in name or (root/name).resolve().parent != root:
        raise ValueError("项目缺少安全的表格副本")
    key = "working_sha256" if data.get("working") else "source_sha256"
    if wb.sha256(root/name) != data[key]:
        raise ValueError("数据副本已被外部修改，请核实后单独导入")
    opts = root/"settings.json"
    settings = json.loads(opts.read_text("utf8")) if opts.is_file() else {}
    return open_table(root/name)[0], settings


def preview(rows, settings, base, previous=None):
    rows = validated(rows)
    cfg, _ = wb.mod.load_config()
    base = Path(base)
    src = base/"data.csv"
    wb.write_table(str(src), rows[0], rows[1:], {"encoding":"utf-8-sig"})
    script = base/"studio_chart.py"
    preset = "nature1" if settings.get("single") else "nature2"
    script.write_text((HERE/"studio_chart.py").read_text("utf8").replace("size=nature2","size="+preset),encoding="utf8")
    project, meta = wb.new_project(cfg, "Figure", str(src), str(script),
                                   preset=preset, root=str(base))
    p = Path(project)
    shutil.copyfile(HERE/"studio_analysis.py",p/"studio_analysis.py")
    if settings["chart"]=="dose":
        adapter = HERE.parent/"mods/drc/templates/dose_response.R"
        if not adapter.is_file():
            raise ValueError("剂量拟合需要组装版 drc 扩展")
        shutil.copyfile(adapter,p/"dose_response.R")
    meta["data"]["source_origin"] = "data.csv"
    wb.write_json(str(p/"project.json"),meta)
    wb.write_json(str(p/"settings.json"),settings)
    if previous is not None:
        for name in ("estimates.csv","comparisons.csv","analysis.json"):
            shutil.copyfile(previous/name,p/(".studio-reuse" if name=="analysis.json" else name))
    results = wb.run_render(cfg,project)
    (p/".studio-reuse").unlink(missing_ok=True)
    errors = [r["detail"] for r in results if r["core"] and r["ok"] is False]
    if errors:
        log = p/"render.log"
        lines = log.read_text("utf8").strip().splitlines() if log.is_file() else []
        raise ValueError("\n".join(errors + lines[-1:]))
    wb.write_json(str(p/"checks.json"),results)
    return p


def save(p, root):
    """Each export creates a sibling version, preserving hand-edited vectors."""
    parent = Path(root)/"projects"
    parent.mkdir(parents=True,exist_ok=True)
    name = "Figure-"+uuid4().hex[:10]
    dest = parent/name
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = Path(tmp)/name
        shutil.copytree(p,stage)
        meta = wb.load_project(str(stage))
        meta["name"] = name
        wb.write_json(str(stage/"project.json"),meta)
        wb.write_report(wb.mod.load_config()[0],str(stage),anon=True)
        stage.rename(dest)
    return dest


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("table")
    ap.add_argument("settings")
    ap.add_argument("output",nargs="?")
    ap.add_argument("--recommend",action="store_true",help="Inspect compatible choices without rendering")
    ap.add_argument("--chart",help="One-time choice, subject to the same checks")
    ap.add_argument("--defaults",action="store_true",help="Read personal appearance preferences")
    args = ap.parse_args()
    import studio_policy as policy
    rows=open_table(args.table)[0]
    opts=json.loads(Path(args.settings).read_text("utf-8-sig"))
    personal=policy.load_defaults() if args.defaults else {}
    if args.recommend:
        result=policy.recommend(rows,{"error":"SEM",**personal,**opts},personal,opts,args.chart)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        raise SystemExit(0 if result["choices"] else 1)
    if not args.output:
        ap.error("请提供输出目录")
    if args.chart or args.defaults or opts.get("chart") in (None,"auto"):
        opts=policy.resolve(rows,opts,personal,opts,args.chart)
    with tempfile.TemporaryDirectory() as tmp:
        project = preview(rows,opts,tmp)
        print(save(project,args.output))
