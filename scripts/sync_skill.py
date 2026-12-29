"""Install a small, backed-up link to this checkout in existing skill directories."""
import argparse
import hashlib
from pathlib import Path
import json
import subprocess
import sys
import tempfile

CORE = Path(__file__).resolve().parents[1]


def pointer():
    guide = CORE/"SKILL.md"
    cli = CORE/"figure.py"
    exe = Path(sys.executable)
    info = json.loads(subprocess.check_output([str(exe),"-I",str(cli),"discover"],cwd=CORE).decode("utf8"))
    if Path(info["core_path"])!=CORE or not info["methods"]:
        raise ValueError("无法验证工作台入口")
    header = guide.read_text("utf8").split("\n---\n",1)[0]
    return f"""{header}
---

# sci-figure-kit

请先读取 `{guide}`，以该文件所在的 Core 为准。此处仅为入口，旁边的旧脚本和目录保留作兼容参考。

在 PowerShell 中检查本机分析、绘图、组图和 Mod 能力。

```powershell
& '{exe}' -I '{cli}' discover
```

将 discover 换为 inspect 加项目路径，或 run 加 UTF-8 请求文件路径，可完成项目读取、只分析、只绘图、Hybrid Graph 和 Layout 导出。
按需读取 `{CORE/'references'/'adapters.md'}`。保留已有数据与项目，默认说明误差来源，交付前检查结果与实际图形。
""".encode("utf8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target",action="append",type=Path,required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply",action="store_true")
    mode.add_argument("--check",action="store_true")
    args = parser.parse_args()
    expected = pointer()
    for directory in args.target:
        path = directory.resolve()/"SKILL.md"
        if path.is_symlink() or path.samefile(CORE/"SKILL.md"):
            raise ValueError("拒绝覆盖权威入口或符号链接")
        old = path.read_bytes()
        if "name: sci-figure-kit" not in old.decode("utf-8-sig").splitlines()[:5]:
            raise ValueError("目标与 sci-figure-kit 不匹配")
        if old!=expected and args.apply:
            backup = path.with_name("SKILL.pre-p252-"+hashlib.sha256(old).hexdigest()[:12]+".bak")
            if not backup.exists():
                with backup.open("xb") as stream:
                    stream.write(old)
            if backup.read_bytes()!=old:
                raise ValueError("备份校验失败")
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as stream:
                stream.write(expected)
            staged = Path(stream.name)
            try:
                if path.read_bytes()!=old:
                    raise ValueError("入口已被修改")
                staged.replace(path)
            finally:
                staged.unlink(missing_ok=True)
            print("backup",backup)
        if path.read_bytes()!=expected:
            raise ValueError("入口未同步 "+str(path))
        print("verified",path)


if __name__=="__main__":
    main()
