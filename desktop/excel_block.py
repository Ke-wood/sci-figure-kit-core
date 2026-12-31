"""Conservative clipboard recognition, never used to infer experimental design."""
import math
import re


def delimiter(text):
    first = text.split("\n",1)[0]
    if "\t" in text:
        return 0
    if ";" in first:
        return 2
    return 1 if "," in first else 0


def number(value):
    try:
        return math.isfinite(float(value))
    except ValueError:
        return False


def suggest(kind,block,headers):
    if len(block)<2 or not block[0]:
        return ""
    first = [s.strip() for s in block[0]]
    offset = int(kind=="Grouped")
    if kind in ("Grouped","Column") and len(block)>2:
        if any(re.fullmatch(r"(?i)(?:R|Rep)\s*1",s.strip()) for s in block[1][offset:]):
            return "replicates"
    if first==headers:
        return "header"
    if kind not in ("Column","Grouped","Long","XY"):
        return ""
    start = int(kind in ("Grouped","Long"))
    if len(first)<2 or any(not v or number(v) for v in first[start:]):
        return ""
    if any(len(r)!=len(first) for r in block[1:]):
        return ""
    values = [v for r in block[1:11] for v in r[start:] if v.strip()]
    return "header" if values and all(map(number,values)) else ""


def expand(kind,block,default_label):
    if kind not in ("Grouped","Column") or len(block)<3:
        raise ValueError("多级表头需要组名、R 编号和数据")
    start = int(kind=="Grouped")
    width = len(block[1])
    if len(block[0])>width or any(len(r)!=width for r in block[2:]):
        raise ValueError("重复编号和数据行必须等宽")
    top = block[0]+[""]*(width-len(block[0]))
    groups,indices = [],[]
    for j in range(start,width):
        name = top[j].strip()
        match = re.fullmatch(r"(?i)(?:R|Rep)\s*([1-9]\d*)",block[1][j].strip())
        if not match:
            raise ValueError("第二行须按组填写 R1、R2… 或 Rep1、Rep2…")
        index = int(match[1])
        if index==1:
            if not name:
                raise ValueError("每组的 R1 上方须填写组名")
            groups.append(name)
            indices.append([])
        if not groups or (name and name!=groups[-1]) or index!=len(indices[-1])+1:
            raise ValueError("请核对组名和连续的重复编号，须从 R1 开始")
        indices[-1].append(j)
    if len(groups)<2:
        raise ValueError("至少需要两组")
    if not start and len(block)!=3:
        raise ValueError("Column 子列表只接受一行观测。含因素水平时请使用 Grouped")
    if start and len(set(map(len,indices)))!=1:
        raise ValueError("Grouped 各组的重复子列数应相同")
    rows = []
    for line in block[2:]:
        if start and not line[0].strip():
            raise ValueError("Grouped 首列须有因素水平")
        for k in range(max(map(len,indices))):
            values = [line[cols[k]] if k<len(cols) else "" for cols in indices]
            rows.append(line[:start]+values)
    return ([top[0].strip() or block[1][0].strip() or default_label] if start else [])+groups,rows
