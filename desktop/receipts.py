"""Self-contained analysis snapshots with bounded, fixed-name extraction."""
from base64 import b64decode, b64encode
import hashlib
import io
import json
import zipfile
import zlib

FILES = ("request.json","settings.json","analysis.json","data.csv","estimates.csv",
         "comparisons.csv","out.png","out.svg","out.pdf")
LIMIT = 32 * 1024 * 1024


def pack(root, source):
    stream = io.BytesIO()
    if sum((root/name).stat().st_size for name in FILES) > LIMIT:
        raise ValueError("单份结果超过 32 MiB，请缩小输入")
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            archive.write(root/name, name)
    raw = stream.getvalue()
    return dict(source=source, sha256=hashlib.sha256(raw).hexdigest(),
                payload=b64encode(raw).decode("ascii"))


def restore(record, request, source, dest):
    if not isinstance(record,dict) or record.get("source") != source:
        raise ValueError("结果来源不符")
    try:
        raw = b64decode(record["payload"],validate=True)
        if hashlib.sha256(raw).hexdigest()!=record["sha256"]:
            raise ValueError("结果校验失败")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if (archive.namelist()!=list(FILES) or sum(f.file_size for f in archive.infolist())>LIMIT
                    or any(f.compress_type!=zipfile.ZIP_DEFLATED for f in archive.infolist())):
                raise ValueError("结果文件清单无效")
            original = json.loads(archive.read("request.json"))
            if not isinstance(original,dict):
                raise ValueError("分析请求无效")
            original.pop("source_name",None)
            if original != {k:v for k,v in request.items() if k!="source_name"}:
                raise ValueError("数据或分析参数已变更")
            for name in FILES:
                (dest/name).write_bytes(archive.read(name))
    except (KeyError, TypeError, RuntimeError, zipfile.BadZipFile, zlib.error, RecursionError) as exc:
        raise ValueError("结果包损坏") from exc
