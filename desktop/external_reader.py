"""Read-only, bounded table sources. No macros, external workbook links or evaluation."""
import io
import hashlib
import json
from datetime import date,datetime,time
from pathlib import Path
import zipfile

from sheet_formats import check_grid,observations
from grid import parse_block

LIMIT = 16*1024*1024


def digest(state):
    return hashlib.sha256(json.dumps(state,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def stamp(path):
    f=Path(path).stat()
    return f.st_mtime_ns,f.st_size,f.st_ino


def workbook(raw):
    import openpyxl
    import defusedxml
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(f.file_size for f in archive.infolist())>96*1024*1024:
            raise ValueError("工作簿解压后超过 96 MiB")
    return openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)


def content(path):
    path=Path(path)
    if path.suffix.lower() not in (".xlsx",".csv",".tsv",".txt") or not path.is_file():
        raise ValueError("请选择 XLSX、CSV 或 TSV 文件")
    with path.open("rb") as f:
        raw=f.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError("外部文件超过 16 MiB")
    return raw


def sheets(path):
    book=workbook(content(path))
    try:
        return [sheet.title for sheet in book.worksheets]
    finally:
        book.close()


def excel_rows(raw,sheet):
    book=workbook(raw)
    try:
        if sheet and sheet not in book.sheetnames:
            raise ValueError("找不到指定工作表，请重新选择")
        ws=book[sheet] if sheet else book.worksheets[0]
        if not hasattr(ws,"iter_rows"):
            raise ValueError("需要普通工作表")
        rows=[]
        ws.reset_dimensions()
        for i,row in enumerate(ws.iter_rows(),1):
            if i>30001 or len(row)>64:
                raise ValueError("工作表超过 30000 条观测或 64 列")
            fields=[]
            for cell in row:
                if cell.data_type in ("f","e"):
                    raise ValueError(f"{ws.title} {cell.coordinate} 为公式或错误值，请先另存为纯数值表")
                v=cell.value
                if isinstance(v,(date,datetime,time)):
                    v=v.isoformat()
                fields.append("" if v is None else str(v))
            while fields and not fields[-1]:
                fields.pop()
            rows.append(fields)
        while rows and not rows[-1]:
            rows.pop()
        width=max(map(len,rows),default=0)
        return [r+[""]*(width-len(r)) for r in rows]
    finally:
        book.close()


def read_grid(path,kind,sheet="",encoding="utf-8-sig",delimiter=",",first_header=True,current_headers=None):
    raw=content(path)
    if Path(path).suffix.lower()==".xlsx":
        rows=excel_rows(raw,sheet)
    else:
        if encoding not in ("utf-8-sig","gb18030","utf-16") or delimiter not in (",","\t",";"):
            raise ValueError("编码或分隔符无效")
        text=raw.decode(encoding)
        if "\x00" in text:
            raise ValueError("发现空字符，请检查编码")
        rows=parse_block(text,delimiter)
    if not rows:
        raise ValueError("未读取到表格")
    cols=[c.strip() for c in rows.pop(0)] if first_header else current_headers
    if not cols:
        raise ValueError("需要列名")
    rows=[row if row else [""]*len(cols) for row in rows]
    check_grid(dict(layout=kind,headers=cols,rows=rows))
    return cols,rows


def read_stable(config):
    args={k:config[k] for k in ("path","kind","sheet","encoding","delimiter","first_header","current_headers")}
    before=stamp(args["path"])
    state=read_grid(**args)
    if stamp(args["path"])!=before:
        raise ValueError("文件写入中，请稍后再试")
    observations(dict(layout=args["kind"],headers=state[0],rows=state[1]))
    return state,before


def changes(old,new,limit=150):
    count=0
    examples=[]
    for i in range(max(len(old[1]),len(new[1]))+1):
        a=old[0] if i==0 else (old[1][i-1] if i<=len(old[1]) else [])
        b=new[0] if i==0 else (new[1][i-1] if i<=len(new[1]) else [])
        for j in range(max(len(a),len(b))):
            x=a[j] if j<len(a) else None
            y=b[j] if j<len(b) else None
            if x!=y:
                count+=1
                if len(examples)<limit:
                    examples.append(["列名" if not i else str(i),str(j+1),
                                     x if x is not None else "〈无〉",y if y is not None else "〈无〉"])
    return count,examples
