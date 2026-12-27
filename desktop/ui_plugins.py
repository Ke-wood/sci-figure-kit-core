"""Declarative desktop extensions. No code loading, project paths or backend registry."""
import json
import re
from pathlib import Path

from PySide6.QtCore import QSaveFile, QIODevice

LABELS = {"project": "项目", "rows": "观测行", "columns": "列数", "missing": "空单元格"}


def discover(root):
    found, issues = {}, []
    for folder in sorted(Path(root).iterdir()) if Path(root).is_dir() else ():
        manifest = folder / "plugin.json"
        if not manifest.is_file():
            continue
        try:
            if (folder.is_symlink() or folder.resolve().parent != Path(root).resolve()
                    or manifest.is_symlink() or manifest.stat().st_size > 16384):
                raise ValueError("无效路径或文件过大")
            obj = json.loads(manifest.read_text("utf-8"))
            if not isinstance(obj, dict) or set(obj) != {"api", "id", "title", "command", "fields"}:
                raise ValueError("清单字段不匹配")
            if (obj["api"] != "figure-studio.ui/1" or obj["id"] != folder.name
                    or not re.fullmatch("[a-z][a-z0-9-]{0,47}", folder.name)):
                raise ValueError("插件标识或接口版本错误")
            for key in ("title", "command"):
                if not isinstance(obj[key], str) or not 1 <= len(obj[key].strip()) <= 48:
                    raise ValueError("名称或命令无效")
            fields = obj["fields"]
            if (not isinstance(fields, list) or not fields or len(fields) > len(LABELS)
                    or any(not isinstance(f, str) or f not in LABELS for f in fields)):
                raise ValueError("请求了不支持的字段")
            found[folder.name] = obj
        except (OSError, ValueError, RecursionError) as exc:
            issues.append(f"{folder.name} · {exc}")
    return found, issues


class Preferences:
    def __init__(self, directory):
        self.path = Path(directory) / "ui-plugins-v1.json"
        self.enabled = set()
        self.error = ""
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text("utf-8"))
                if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
                    raise ValueError("插件配置无效")
                self.enabled.update(data)
            except (OSError, ValueError, RecursionError) as exc:
                self.error = str(exc)

    def toggle(self, key, on):
        if self.error:
            raise OSError(self.error)
        updated = self.enabled | {key} if on else self.enabled - {key}
        self.path.parent.mkdir(exist_ok=True, parents=True)
        file = QSaveFile(str(self.path))
        payload = json.dumps(sorted(updated)).encode()
        if (not file.open(QIODevice.OpenModeFlag.WriteOnly)
                or file.write(payload) != len(payload) or not file.commit()):
            raise OSError(file.errorString())
        self.enabled = updated
