"""Shared journal-inspired visual profiles, loaded as data only."""
from pathlib import Path
import json

root = Path(__file__).resolve().parents[1]
folder = root.parent/"mods/mods"
if not folder.is_dir():
    folder = root/"mods"
catalog = folder/"sci-figure/templates/journal_profiles.json"
PROFILES = json.loads(catalog.read_text("utf8")) if catalog.is_file() else {}
SPREAD = ("SD","SEM","95% CI","Bootstrap")
INDEPENDENT = ("describe","welch","oneway","welch_anova")


def validate_press(value):
    if (not isinstance(value,dict) or set(value)!={"profile","legend","smart"}
            or value["profile"] not in ("","nature","science","cell")
            or value["legend"] not in ("auto","right","top","original") or type(value["smart"])!=bool):
        raise ValueError("出版主题或排版设置无效")


def physical(style):
    fine = style.get("fine",{})
    key = fine.get("press",{}).get("profile")
    spec = {}
    if key:
        if key not in PROFILES:
            raise ValueError("请同步 sci-figure 出版主题")
        spec = {k:PROFILES[key][k] for k in ("family","font_pt","stroke_pt")}
    return {**spec,**fine.get("publication",{})}


def printed(style):
    fine = (style or {}).get("fine",{})
    return bool(fine.get("native") or fine.get("hybrid") or fine.get("composition") or fine.get("labels") or fine.get("group_legend") or fine.get("layers") or fine.get("publication") or fine.get("press") or fine.get("spread"))
