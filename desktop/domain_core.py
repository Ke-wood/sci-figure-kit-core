"""Allowlisted local scientific extensions, with explicit input and versioned exports."""
import csv
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys

TOOLS = {
    "tox_response": ("mixture-tox","Dose response · LC50","dose,affected,total","剂量须为正，独立二项计数，响应随剂量递增。"),
    "ecology_diversity": ("ssdtools","Alpha diversity","sample,taxon,count","样本内分类单元计数。重采样区间仅反映样本内不确定性。"),
    "network_profile": ("network-tox","Weighted network","source,target,weight","本地无向网络。阈值敏感性不代表置信区间。"),
    "prediction_audit": ("rms","External validation · DCA","outcome,probability","独立验证集的 0/1 结局与固定预测概率，不重新拟合。")
}


def sample(key):
    rows = {
        "tox_response":[(.25,1,40),(.5,5,40),(1,12,40),(2,19,40),(4,31,40),(8,36,40),(16,39,40)],
        "ecology_diversity":[(s,t,c) for s,counts in zip("ABC",[(30,40,10,6),(66,10,3,4),(25,25,25,25)])
                             for t,c in zip(["Alpha","Beta","Gamma","Delta"],counts)],
        "network_profile":[("A","B",.8),("A","C",.72),("B","C",.95),("C","D",.23),
                           ("D","E",.66),("E","F",.85),("D","F",.74),("A","F",.12)],
        "prediction_audit":[(int((i*37)%101 < 5+10*(i%10)),(i%10+.5)/10) for i in range(240)]
    }
    return encode(TOOLS[key][2].split(","),rows[key])


def encode(columns,rows):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(columns)
    writer.writerows(rows)
    return buf.getvalue().encode("utf8")


def root():
    core = Path(__file__).resolve().parents[1]
    tree = core.parent/"mods"/"mods"
    return tree if tree.is_dir() else core/"mods"


def execute(key,folder):
    mid,title,fields,_ = TOOLS[key]
    entry = root()/mid/"templates"/(key+".py")
    if not entry.is_file():
        raise ValueError("请同步 Mods 仓库，缺少 "+entry.name)
    src = folder/"input.csv"
    dst = folder/"results"
    runpy.run_path(str(entry))["run"](src,dst)
    for fmt in ("png","pdf","svg"):
        if not (dst/("figure."+fmt)).stat().st_size:
            raise ValueError("导出文件不完整")
    manifest = dict(method=key,mod=mid,columns=fields,template_sha256=hashlib.sha256(entry.read_bytes()).hexdigest(),
                    source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),python=sys.version.split()[0])
    (folder/"manifest.json").write_text(json.dumps(manifest,indent=2),"utf8")
