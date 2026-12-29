"""Read-only inventory of scientific Mods and how the desktop uses them."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path


DESKTOP = Path(__file__).resolve().parent
CORE = DESKTOP.parent
RECOMMENDATION_RE = re.compile(r"[\w-]+/[\w-][\w.-]*")


def _alternative(kind, target, label, detail):
    return {"kind": kind, "target": target, "label": label, "detail": detail}


MOD_GUIDE = {
    "sci-figure": {
        "workbench": (
            "Analyze/Graph：独立组、配对、重复测量/混合模型、双/三因素、回归/生存/ROC、相关/聚类/PCA、表达与富集",
            "Graph/Layout：读取 templates 重绘图形，journal_profiles 提供出版主题与统一误差表达",
            "Interval plot · Mod results：按来源上下限重绘，不重新检验",
        ),
        "overlaps": (
            "ggpubfigs：配对分析与期刊主题/配色形成 Python 与 R 对照",
            "工作台 Analyze/Graph 直接复用本 Mod 模板，不是另一套独立实现",
        ),
        "retain": "保留默认 Python 统计与绘图主路径、输入回执、矢量导出及不能被上游覆盖的本地改良模板。",
        "alternatives": (
            _alternative("mod", "ggpubfigs", "ggpubfigs", "R 配对分析、主题与色板对照"),
            _alternative("workbench", "analyze", "工作台 Analyze", "从数据表进入同一批本地模板的分析入口"),
        ),
    },
    "ggpubfigs": {
        "workbench": (
            "Analyze：Paired t-test · R 直接调用 templates/paired-effect.R",
            "配色对照：wong_eight 进入统一色板预览，theme-demo.R 可浏览",
        ),
        "overlaps": (
            "sci-figure：配对分析以及期刊主题/配色存在对照",
            "khroma、paletteer、palettable、colorcet：进入同一个配色预览",
        ),
        "retain": "保留 R 对照、wong_eight 的准确来源与 ggplot2 期刊主题，不按色板名称硬合并。",
        "alternatives": (
            _alternative("mod", "sci-figure", "sci-figure", "默认 Python 统计与绘图路径"),
            _alternative("palette", "", "配色对照", "并排查看并合并同色序来源"),
            _alternative("mod", "khroma", "khroma", "R 色觉安全分类色板"),
        ),
    },
    "icarus-figures": {
        "workbench": ("未直接接入；保留独立 omicverse 环境，按 docs.md 单独调用 paperfig",),
        "overlaps": ("sci-figure：普通图型与雨云图区间叠加部分重叠",),
        "retain": "保留独立环境的特色图型；普通图不切换到 omicverse，也不能用 PyPI 同名包替代。",
        "alternatives": (
            _alternative("mod", "sci-figure", "sci-figure", "常规图型与区间叠加"),
        ),
    },
    "khroma": {
        "workbench": ("配色对照：khroma/bright 六色分类板进入统一预览",),
        "overlaps": ("paletteer、palettable、colorcet、ggpubfigs：色板检索与配色能力重叠",),
        "retain": "保留 Tol 分类色板与色觉检查来源，色觉模拟可与 colorspace 配合使用。",
        "alternatives": (
            _alternative("palette", "", "配色对照", "在统一预览中查看离散与连续色板"),
            _alternative("mod", "paletteer", "paletteer", "R 跨库色板检索"),
            _alternative("mod", "palettable", "palettable", "Python 固定色表"),
        ),
    },
    "colorcet": {
        "workbench": ("配色对照：colorcet/fire 进入连续色板预览",),
        "overlaps": ("palettable、paletteer、khroma：连续与分类色板能力重叠",),
        "retain": "保留 Python 连续与大类别色板及直接访问，灰度和色觉结果仅供人工复核。",
        "alternatives": (
            _alternative("palette", "", "配色对照", "在统一预览中检查色序、灰度与色觉模拟"),
            _alternative("mod", "palettable", "palettable", "Python 固定离散色表"),
        ),
    },
    "paletteer": {
        "workbench": ("配色对照：paletteer/Set2 进入统一色板预览",),
        "overlaps": ("palettable、khroma、colorcet、ggpubfigs：配色与色板来源重叠",),
        "retain": "保留 R 跨库检索与专属来源；升级前必须比较色值，不能改变旧图。",
        "alternatives": (
            _alternative("palette", "", "配色对照", "相同类型与色序只展示一次，保留来源"),
            _alternative("mod", "palettable", "palettable", "Python 固定色表"),
            _alternative("mod", "khroma", "khroma", "R 分类色板"),
        ),
    },
    "palettable": {
        "workbench": ("配色对照：palettable/Set2 进入统一色板预览",),
        "overlaps": ("paletteer、khroma、colorcet、ggpubfigs：配色能力与重复色序重叠",),
        "retain": "保留 Python 直接访问和专属色表；Set2 等重复色序在统一预览中折叠显示。",
        "alternatives": (
            _alternative("palette", "", "配色对照", "并排核对重复色序与各来源"),
            _alternative("mod", "paletteer", "paletteer", "R 跨库色板检索"),
            _alternative("mod", "colorcet", "colorcet", "连续色板与色觉方案"),
        ),
    },
    "drc": {
        "workbench": ("Analyze：Dose-response · LL.4 调用 templates/dose_response.R",),
        "overlaps": (
            "工作台 Dose-response · LL.4 直接使用本 Mod 适配器，不是重复实现",
            "mixture-tox、ssdtools：同属毒理建模，但联合毒性与 SSD 的输入和输出不同",
        ),
        "retain": "保留专业剂量反应拟合、EC50/ED50、hormesis 与置信区间；旧入口继续可用。",
        "alternatives": (
            _alternative("workbench", "analyze", "工作台 Analyze", "选择 Dose-response · LL.4"),
            _alternative("mod", "mixture-tox", "mixture-tox", "两种以上污染物的联合毒性"),
            _alternative("mod", "ssdtools", "ssdtools", "物种敏感度分布与 HC5"),
        ),
    },
    "growthcurver": {
        "workbench": ("未直接接入；需在 R 环境按 templates/growth_curve.R 单独调用",),
        "overlaps": ("drc：同为曲线拟合，但生长速率、代时、AUC 与剂量反应参数不同",),
        "retain": "保留生长曲线与批量微孔板分析；不与剂量反应模型互相替代。",
        "alternatives": (
            _alternative("mod", "drc", "drc", "剂量反应曲线与 EC50/ED50"),
        ),
    },
    "mixture-tox": {
        "workbench": ("领域分析 · 二项剂量响应与 LC50（独立 Python 模板 tox_response.py）","其他路径 · intervals.csv 可进入 Interval plot · Mod results，合成样图可在本中心查看",),
        "overlaps": (
            "drc、ssdtools：毒理建模范围重叠，但 CA/IA 联合预测目标不同",
            "Interval plot：只展示已计算区间，不重算 CA/IA",
        ),
        "retain": "保留 CA/IA 预测、TU 与 MDR；不可达目标需明确标记，旧结论可复算。",
        "alternatives": (
            _alternative("mod", "drc", "drc", "单曲线剂量反应拟合"),
            _alternative("mod", "ssdtools", "ssdtools", "物种敏感度分布"),
            _alternative("workbench", "intervals", "区间图入口", "在 Analyze 选择 Interval plot · Mod results"),
        ),
    },
    "ssdtools": {
        "workbench": ("领域分析 · 群落多样性与 Bootstrap 区间（独立 Python 模板 ecology_diversity.py）","其他路径 · 需在 R 环境按 templates/ssd_hc5.R 单独调用",),
        "overlaps": ("drc、mixture-tox：生态毒理建模范围相邻，但 SSD 与其他模型单位不同",),
        "retain": "保留多分布 SSD、AIC 加权与 HC5/PNEC，不能由单曲线模型替代。",
        "alternatives": (
            _alternative("mod", "drc", "drc", "剂量反应曲线"),
            _alternative("mod", "mixture-tox", "mixture-tox", "混合物联合毒性"),
        ),
    },
    "pydeseq2": {
        "workbench": ("未直接接入；P2.5 表达分析当前通过 sci-figure expression.R 调用 R 后端",),
        "overlaps": (
            "limma：同为差异表达，但原始 counts 负二项模型与线性模型假设不同",
            "sci-figure：工作台表达、火山图与质量检查使用其模板",
        ),
        "retain": "保留 Python 原始计数差异表达路径；升级需在隔离环境验证，不能改动共享环境。",
        "alternatives": (
            _alternative("mod", "limma", "limma", "R 线性模型与 limma-voom"),
            _alternative("workbench", "analyze", "工作台 Analyze", "Counts 的 DESeq2/limma-voom/edgeR 入口"),
            _alternative("mod", "sci-figure", "sci-figure", "表达分析与火山图模板"),
        ),
    },
    "limma": {
        "workbench": ("Analyze 表达分析间接调用：sci-figure/expression.R 使用 limma-voom 与 limma · eBayes",),
        "overlaps": (
            "pydeseq2：同为差异表达；芯片/线性模型与原始 counts 模型前提不同",
            "sci-figure：工作台表达分析与 QC 由该 Mod 的模板调度",
        ),
        "retain": "保留线性模型、经验贝叶斯和 limma-voom；工作台表达方法直接依赖已装载 R 包。",
        "alternatives": (
            _alternative("mod", "pydeseq2", "pydeseq2", "Python 原始计数差异表达"),
            _alternative("workbench", "analyze", "工作台 Analyze", "limma-voom 与 limma · eBayes"),
        ),
    },
    "clusterprofiler": {
        "workbench": ("未直接接入；工作台富集当前走 enrichment-gseapy 的离线 ORA/GSEA",),
        "overlaps": (
            "enrichment-gseapy：同为富集分析，R 注释库与离线 GMT 的映射方式不同",
            "sci-figure：工作台富集结果表与图形模板",
        ),
        "retain": "保留 R 的 GO/KEGG/GSEA 专业接口与物种注释链；不能把未装注释库当作已覆盖。",
        "alternatives": (
            _alternative("mod", "enrichment-gseapy", "enrichment-gseapy", "离线 ORA/GSEA 与 GMT"),
            _alternative("mod", "sci-figure", "sci-figure", "富集结果表与区间图模板"),
            _alternative("workbench", "analyze", "工作台 Analyze", "Ora / Preranked GSEA 入口"),
        ),
    },
    "enrichment-gseapy": {
        "workbench": (
            "Analyze：ORA / Preranked GSEA 调用 templates/pathway_stats.py",
            "绘图由 sci-figure/evidence_plot.py 完成；合成 intervals.csv 与样图可在本中心预览",
        ),
        "overlaps": (
            "clusterprofiler：同为富集分析，离线 GMT 与 R 注释库路径不同",
            "sci-figure：结果为工作台统一图形模板的输入",
        ),
        "retain": "保留离线 ORA/GSEA、条件优势比精确区间与背景集记录；P2.5 工作台直接接入。",
        "alternatives": (
            _alternative("mod", "clusterprofiler", "clusterprofiler", "R GO/KEGG/GSEA"),
            _alternative("mod", "sci-figure", "sci-figure", "富集图形模板"),
            _alternative("workbench", "analyze", "工作台 Analyze", "Ora / Preranked GSEA"),
        ),
    },
    "wgcna": {
        "workbench": ("未直接接入；需在 R 环境按 docs.md 单独调用 WGCNA",),
        "overlaps": ("network-tox：都处理网络，但共表达模块与毒物靶点 PPI 的数据来源不同",),
        "retain": "保留共表达模块、模块-性状关联与枢纽基因；样本不足或原始 counts 未归一化时不应强跑。",
        "alternatives": (
            _alternative("mod", "network-tox", "network-tox", "离线靶点 PPI 网络与阈值敏感性"),
        ),
    },
    "network-tox": {
        "workbench": ("领域分析 · 离线加权网络与阈值敏感性（独立 Python 模板 network_profile.py）","其他路径 · intervals.csv 可进入 Interval plot · Mod results，合成样图可在本中心查看",),
        "overlaps": (
            "wgcna：网络分析目标不同；交集后的富集可由 enrichment-gseapy 或 clusterprofiler 处理",
            "Interval plot：只展示阈值敏感性区间，不触发在线 STRING 查询",
        ),
        "retain": "保持手选与本地边表入口，在线查询外发成本单独确认；阈值范围不冒充置信区间。",
        "alternatives": (
            _alternative("mod", "wgcna", "wgcna", "共表达模块"),
            _alternative("mod", "enrichment-gseapy", "enrichment-gseapy", "交集基因的离线富集"),
            _alternative("workbench", "intervals", "区间图入口", "在 Analyze 选择 Interval plot · Mod results"),
        ),
    },
    "maftools": {
        "workbench": ("未直接接入；需在 R 环境按 templates/oncoplot.R 单独调用",),
        "overlaps": ("sci-figure：热图外观有部分视觉重叠，但 MAF 解析与突变统计不可替代",),
        "retain": "保留 MAF 格式解析、oncoplot、TiTv 与突变负荷；尚未验证真实肿瘤数据。",
        "alternatives": (
            _alternative("mod", "sci-figure", "sci-figure", "仅热图视觉与出版样式可参考，不能替代 MAF 解析"),
        ),
    },
    "rms": {
        "workbench": ("领域分析 · 外部预测验证、校准与决策曲线（独立 Python 模板 prediction_audit.py）","其他路径 · 工作台提供自有 OLS/Logistic/Cox/ROC/验证入口，但不调用 rms",),
        "overlaps": (
            "工作台回归、生存与 ROC：统计能力重叠，工作台未提供 rms 的列线图与 boot 校准",
            "shap：模型解释与模型校准边界不同，不能互相替代",
        ),
        "retain": "保留 nomogram、校准曲线与规范化系数/HR 表；升级前在隔离副本比较系数和预测。",
        "alternatives": (
            _alternative("workbench", "analyze", "工作台 Analyze", "OLS、Logistic、Cox、ROC 与验证"),
            _alternative("mod", "shap", "shap", "只解释特征贡献，不替代校准"),
        ),
    },
    "shap": {
        "workbench": ("未直接接入；需在 figkit 环境按 templates/shap_explain.py 单独调用",),
        "overlaps": (
            "工作台回归诊断与系数：特征解释目标相邻，但不提供单样本 SHAP 归因",
            "rms：SHAP 不能替代校准曲线和临床预测评估",
        ),
        "retain": "保留单样本归因、全局重要性与依赖图；明确贡献值不代表因果效应。",
        "alternatives": (
            _alternative("workbench", "analyze", "工作台 Analyze", "回归、ROC 与模型诊断"),
            _alternative("mod", "rms", "rms", "列线图与 boot 校准"),
        ),
    },
    "prism": {
        "workbench": ("不启动 Prism；已有结果或 intervals.csv 可在 Interval plot · Mod results 重绘，合成样图可在本中心查看",),
        "overlaps": (
            "工作台 ANOVA、配对、回归与剂量反应：通用统计能力重叠",
            "spss：商业软件文件桥接与专属程序入口重叠",
        ),
        "retain": "保留 .prism 模板与 results.json 读写；专属文件接口不能由工作台通用分析替代。",
        "alternatives": (
            _alternative("workbench", "analyze", "工作台 Analyze", "独立组、配对、回归与剂量反应"),
            _alternative("workbench", "intervals", "区间图入口", "导入已算均值差与来源区间"),
            _alternative("mod", "spss", "spss", "另一商业统计程序文件桥"),
        ),
    },
    "spss": {
        "workbench": ("不启动 SPSS；OXML/结果表可解析，intervals.csv 可在 Interval plot · Mod results 重绘，合成样图可在本中心查看",),
        "overlaps": (
            "工作台 ANOVA、混合模型、秩检验、回归与 Logistic：统计能力重叠",
            "prism：商业软件专属读写与显式调用方式相邻",
        ),
        "retain": "保留 production 作业、MIXED/PROBIT 等 SPSS 语法路径与 OXML 读取；不静默启动程序。",
        "alternatives": (
            _alternative("workbench", "analyze", "工作台 Analyze", "独立组、混合模型、回归与 ROC"),
            _alternative("workbench", "intervals", "区间图入口", "导入来源区间重绘"),
            _alternative("mod", "prism", "prism", "Prism 模板与 results.json"),
        ),
    },
    "grobid-bridge": {
        "workbench": ("未直接接入；文献结构化属于实验能力，与绘图/统计工作台分离",),
        "overlaps": ("无绘图或统计重叠；与通用文档转换工具目标不同，不进入绘图默认入口",),
        "retain": "保留 PDF 到 TEI/书目元数据的桥接入口；服务端和客户端尚未实测，保持实验性。",
        "alternatives": (),
    },
}


def runtime_root():
    raw = os.environ.get("SCI_FIG_ROOT")
    if raw:
        return Path(raw)
    return Path("D:/app") if os.name == "nt" else Path.home() / ".sci-fig"


def load_runtime_config(root=None):
    root = Path(root) if root is not None else runtime_root()
    for raw in (
        os.getenv("SCI_FIG_ENVS"),
        CORE / "envs.json",
        root / "envs/envs.json",
    ):
        if not raw:
            continue
        path = Path(raw)
        if not path.is_file():
            continue
        try:
            config = json.loads(path.read_text("utf8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"环境配置无法读取 · {exc}") from exc
        if not isinstance(config, dict) or not isinstance(config.get("mods_vendor", ""), str):
            raise ValueError("环境配置无效")
        return config, path
    return {}, None


def vendor_file(root=None, config=None):
    root = Path(root) if root is not None else runtime_root()
    if config is None:
        config, _ = load_runtime_config(root)
    if not isinstance(config, dict) or not isinstance(config.get("mods_vendor", ""), str):
        raise ValueError("环境配置无效")
    vendor = config.get("mods_vendor", "")
    if vendor:
        return Path(vendor.replace("{root}", str(root))) / "_state.json"
    return root / "envs/_mods/_state.json"


def _read_state(state, root=None, config=None):
    if isinstance(state, dict):
        data = state
        path = None
    else:
        path = Path(state) if state is not None else vendor_file(root, config)
        if not path.is_file():
            return None, {}, path
        try:
            data = json.loads(path.read_text("utf8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Mod 状态格式无效 · {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("mods"), dict):
        raise ValueError("Mod 状态格式无效")
    return data, data["mods"], path


def load_catalog(root):
    path = Path(root) / "_catalog.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text("utf8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"任务目录格式无效 · {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("任务目录格式无效")
    return data


def group_catalog(catalog, available):
    groups, hints = {}, {}
    for group in catalog.get("tasks", []):
        if not isinstance(group, dict):
            continue
        tools = group.get("tools")
        name = group.get("name")
        if not isinstance(tools, dict) or not isinstance(name, str) or not name:
            continue
        ids = []
        for mid, hint in tools.items():
            if mid in available:
                ids.append(mid)
                hints[mid] = str(hint)
        if ids:
            groups[name] = ids
    projects = []
    for item in catalog.get("recommendations", []):
        if not isinstance(item, dict):
            continue
        repo = item.get("repo")
        summary = item.get("summary")
        if not isinstance(repo, str) or not RECOMMENDATION_RE.fullmatch(repo):
            continue
        if not isinstance(summary, str) or not summary:
            continue
        projects.append((repo, "仅推荐", str(item.get("env") or ""),
                         summary + "\nhttps://github.com/" + repo))
    return groups, hints, projects


def _same_path(first, second):
    if not first or not second:
        return False
    try:
        left = os.path.normcase(str(Path(first).resolve()))
        right = os.path.normcase(str(Path(second).resolve()))
    except OSError:
        left = os.path.normcase(os.path.abspath(str(first)))
        right = os.path.normcase(os.path.abspath(str(second)))
    return left == right


def _normal_dist(name):
    return re.sub(r"[-_.]+", "_", str(name)).casefold()


def _python_prefix(executable):
    path = Path(executable)
    if path.parent.name.casefold() in ("scripts", "bin"):
        return path.parent.parent
    return path.parent


def _site_packages_for(executable):
    if not executable:
        return None
    path = Path(executable)
    if path.name.casefold() in ("site-packages", "dist-packages") and path.is_dir():
        return path
    prefix = _python_prefix(path)
    candidates = [
        prefix / "Lib" / "site-packages",
        prefix / "lib" / "site-packages",
        prefix / "lib64" / "site-packages",
    ]
    for base in (prefix / "lib", prefix / "lib64"):
        if base.is_dir():
            candidates.extend(sorted(base.glob("python*/site-packages")))
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def _site_packages_from_path(path):
    current = Path(path)
    if current.is_file():
        current = current.parent
    for parent in (current, *current.parents):
        if parent.name.casefold() in ("site-packages", "dist-packages"):
            return parent if parent.is_dir() else None
    return None


def _metadata_version(meta):
    path = meta / "METADATA"
    if path.is_file():
        try:
            for line in path.read_text("utf8", errors="replace").splitlines():
                if line.startswith("Version:"):
                    return line.split(":", 1)[1].strip()
        except OSError:
            pass
    if meta.name.endswith(".dist-info"):
        stem = meta.name[:-10]
        parts = stem.split("-", 1)
        if len(parts) == 2 and parts[1]:
            return parts[1]
    return None


def _dist_info_version(site, dist, import_name):
    if not site or not site.is_dir():
        return None
    wanted = []
    if dist:
        wanted.append(_normal_dist(dist))
    if import_name:
        wanted.append(_normal_dist(import_name.split(".")[0]))
    if not wanted:
        return None
    matches = []
    try:
        entries = sorted(site.iterdir())
    except OSError:
        return None
    for meta in entries:
        if not meta.is_dir() or not meta.name.endswith(".dist-info"):
            continue
        key = _normal_dist(meta.name[:-10].split("-", 1)[0])
        for rank, item in enumerate(wanted):
            if key == item:
                version = _metadata_version(meta)
                if version:
                    matches.append((rank, version))
                break
    return min(matches)[1] if matches else None


def _description_version(package):
    description = Path(package) / "DESCRIPTION"
    if not description.is_file():
        return None
    try:
        for line in description.read_text("utf8", errors="replace").splitlines():
            if line.startswith("Version:"):
                return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def _verify_info(detail):
    if not isinstance(detail, str) or not detail.strip():
        return None, None
    text = detail.strip()
    if " @ " in text:
        left, path = text.rsplit(" @ ", 1)
        version = None
        match = re.search(
            r"(?<![\w.-])(v?\d+(?:\.\d+)+(?:[-._+][A-Za-z0-9]+)*)\s*$",
            left,
        )
        if match:
            version = match.group(1)
        return version, Path(path.strip())
    for marker in ("自写方法在位：", "代码在位："):
        if marker in text:
            return None, Path(text.split(marker, 1)[1].strip())
    return None, None


def _python_install(info, manifest, config, verify_path):
    installed = info.get("installed") if isinstance(info.get("installed"), dict) else {}
    install = manifest.get("install") if isinstance(manifest.get("install"), dict) else {}
    env_name = manifest.get("env")
    target = installed.get("target")
    executable = target
    if not executable and config and env_name:
        executable = config.get(f"{env_name}_python")
    site = _site_packages_for(executable)
    if not site and verify_path is not None:
        site = _site_packages_from_path(verify_path)
    import_name = install.get("import_name") or str(manifest.get("id") or "").replace("-", "_")
    top = str(import_name).split(".")[0]
    runtime = None
    if site:
        package = site / top
        module = site / (top + ".py")
        if package.exists():
            runtime = package
        elif module.exists():
            runtime = module
    if runtime is None and verify_path is not None and verify_path.exists():
        runtime = verify_path.parent if verify_path.is_file() else verify_path
    dist = install.get("dist") or re.split(r"[=<>!\[]", str(install.get("spec") or ""))[0].strip()
    version = _dist_info_version(site, dist, import_name)
    return runtime, version


def _r_install(info, manifest, config, verify_path):
    installed = info.get("installed") if isinstance(info.get("installed"), dict) else {}
    install = manifest.get("install") if isinstance(manifest.get("install"), dict) else {}
    package_name = install.get("pkg") or install.get("import_name") or manifest.get("id")
    libraries = []
    target = installed.get("target")
    if target:
        target_path = Path(target)
        if target_path.name.casefold() in ("library", "site-library"):
            libraries.append(target_path)
        elif target_path.name.casefold().startswith("rscript"):
            libraries.append(target_path.parent.parent / "library")
    if config and config.get("r_lib"):
        libraries.append(Path(config["r_lib"]))
    runtime = None
    for library in libraries:
        package = library / str(package_name)
        if package.is_dir():
            runtime = package
            break
    if runtime is None and verify_path is not None and verify_path.exists():
        runtime = verify_path if verify_path.is_dir() else verify_path.parent
    version = _description_version(runtime) if runtime else None
    return runtime, version


def _source_version(source):
    if not isinstance(source, dict):
        return "未标注"
    if source.get("kind") == "local":
        return "本地自写"
    ref = str(source.get("ref") or "").strip()
    sha = str(source.get("sha") or "").strip()
    if ref and sha and ref != sha:
        return f"{ref} · {sha}"
    if ref:
        return ref
    if sha:
        return sha
    return "未固定版本"


def _version_relation(source, mod_type, actual_version, status):
    if actual_version:
        source = source if isinstance(source, dict) else {}
        ref = str(source.get("ref") or "").strip()
        sha = str(source.get("sha") or "").strip()
        if ref and re.search(r"当前|release|Bioconductor|自动解析", ref, re.I):
            return f"上游为动态/系列声明；实际 {actual_version}"
        canonical = lambda value: value[1:] if value[:1].lower() == "v" and value[1:2].isdigit() else value
        if ref and canonical(ref) == canonical(str(actual_version)):
            return f"一致（{actual_version}）"
        if ref or sha:
            return f"清单按源码钉版；实际 {actual_version}"
        return f"已检测实际 {actual_version}"
    if mod_type in ("snippets", "mplstyle", "rstyle"):
        return "本地源码/模板型，无包版本"
    if status in ("未装载", "状态未知"):
        return "未检测到实际包版本"
    return "已记录装载但未检测到包版本"


def _template_files(mod_dir, manifest):
    templates_dir = mod_dir / "templates"
    present = []
    if templates_dir.is_dir():
        for path in templates_dir.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                present.append(path.relative_to(mod_dir).as_posix())
    present = sorted(set(present))
    raw_declared = manifest.get("templates") if isinstance(manifest.get("templates"), list) else []
    declared = sorted(set(
        str(item).replace("\\", "/").lstrip("./")
        for item in raw_declared
        if str(item).strip()
    ))
    missing = sorted(set(declared) - set(present))
    extra = sorted(set(present) - set(declared))
    return present, declared, missing, extra


def _latest_change(mod_dir):
    latest = 0.0
    try:
        paths = mod_dir.rglob("*")
        for path in paths:
            if "__pycache__" in path.parts or not path.is_file():
                continue
            try:
                latest = max(latest, path.stat().st_mtime)
            except OSError:
                continue
    except OSError:
        return None
    if not latest:
        return None
    return datetime.fromtimestamp(latest).strftime("%Y-%m-%d %H:%M")


def _path_relation(mod_type, source_path, runtime_path, recorded_path):
    source_exists = bool(source_path and Path(source_path).is_dir())
    runtime_exists = bool(runtime_path and Path(runtime_path).exists())
    recorded_exists = bool(recorded_path and Path(recorded_path).exists())
    if mod_type in ("snippets", "mplstyle", "rstyle"):
        if not recorded_path:
            return "状态未记录路径；工作台读取当前本地源码", None
        same = runtime_exists and _same_path(runtime_path, recorded_path)
        if same:
            return "状态记录与工作台源码一致", True
        if not recorded_exists:
            return "状态路径不存在；工作台读取当前本地源码", False
        if source_exists:
            return "状态记录与工作台源码不同；工作台读取当前本地源码", False
        return "本地源码目录不存在；状态路径不在当前清单目录", False
    if runtime_path and recorded_path:
        same = runtime_exists and _same_path(runtime_path, recorded_path)
        if same:
            return "状态记录与运行包路径一致", True
        if recorded_exists:
            return "状态源码缓存与运行包分离", False
        return "运行包在位；状态源码缓存不存在", False
    if runtime_path and runtime_exists:
        return "检测到运行包；状态未记录源码路径", None
    if recorded_path and recorded_exists:
        return "仅状态源码在位；未检测到环境运行包", False
    if recorded_path:
        return "未检测到运行包；状态源码路径不存在", False
    return "未检测到运行包或源码路径", None


def _build_record(manifest_path, state_mods, catalog_entry, task_name, config):
    manifest = json.loads(manifest_path.read_text("utf8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"{manifest_path.parent.name} 的 Mod 清单无效")
    mid = manifest.get("id")
    if mid != manifest_path.parent.name:
        raise ValueError(f"目录与 Mod ID 不符 {mid}")
    mod_dir = manifest_path.parent
    info = state_mods.get(mid) if isinstance(state_mods, dict) else None
    info = info if isinstance(info, dict) else {}
    phase = info.get("phase") if isinstance(info.get("phase"), dict) else {}
    resolved = info.get("resolved") if isinstance(info.get("resolved"), dict) else {}
    installed = info.get("installed") if isinstance(info.get("installed"), dict) else {}
    verify = info.get("verify") if isinstance(info.get("verify"), dict) else {}
    loaded = bool(phase.get("activated") or phase.get("fetched"))
    enabled = str(info.get("enabled", True)).strip().lower() not in ("false", "0", "no", "off")
    if state_mods is None:
        status = "状态未知"
    elif not loaded:
        status = "未装载"
    elif not enabled:
        status = "后端禁用"
    else:
        status = "已装载"
    manifest_source = manifest.get("source") if isinstance(manifest.get("source"), dict) else {}
    catalog_source = catalog_entry.get("source") if isinstance(catalog_entry.get("source"), dict) else {}
    source = manifest_source or catalog_source
    summary = str(manifest.get("summary") or catalog_entry.get("summary") or "")
    mod_type = manifest.get("type") or catalog_entry.get("type")
    verify_version, verify_path = _verify_info(verify.get("detail"))
    if mod_type in ("rpkg", "rgh"):
        runtime_path, runtime_version = _r_install(info, manifest, config, verify_path)
    elif mod_type in ("pypkg", "pysrc"):
        runtime_path, runtime_version = _python_install(info, manifest, config, verify_path)
    else:
        runtime_path = mod_dir if mod_dir.is_dir() else None
        runtime_version = None
    if runtime_version is None and verify_version:
        runtime_version = verify_version
    recorded_value = installed.get("pkg_root")
    recorded_path = Path(recorded_value) if recorded_value else None
    relation, path_match = _path_relation(mod_type, mod_dir, runtime_path, recorded_path)
    present, declared, missing, extra = _template_files(mod_dir, manifest)
    examples = []
    examples_dir = mod_dir / "examples"
    if examples_dir.is_dir():
        examples = sorted(
            str(path)
            for path in examples_dir.glob("*.png")
            if path.is_file()
        )
    guide = MOD_GUIDE.get(mid, {})
    workbench = list(guide.get("workbench") or ("未登记工作台直连能力；按 docs.md 手动调用",))
    overlaps = list(guide.get("overlaps") or ("未登记重叠能力",))
    retain = str(guide.get("retain") or "按当前清单和 docs.md 保留。")
    alternatives = [dict(item) for item in guide.get("alternatives", ())]
    raw_url = str(source.get("url") or resolved.get("url") or "")
    install_method = installed.get("method")
    if isinstance(install_method, list):
        install_method = " ".join(str(item) for item in install_method)
    return {
        "id": mid,
        "name": str(manifest.get("name") or catalog_entry.get("name") or mid),
        "type": mod_type,
        "env": manifest.get("env") if manifest.get("env") is not None else catalog_entry.get("env"),
        "purpose": manifest.get("purpose") or catalog_entry.get("purpose") or "plot",
        "summary": summary,
        "status": status,
        "enabled": enabled,
        "task": task_name,
        "manifest_path": str(manifest_path),
        "source_path": str(mod_dir),
        "source_exists": mod_dir.is_dir(),
        "source_kind": source.get("kind"),
        "source_url": raw_url,
        "source_ref": source.get("ref"),
        "source_sha": source.get("sha"),
        "source_version": _source_version(source),
        "templates": present,
        "declared_templates": declared,
        "missing_templates": missing,
        "extra_templates": extra,
        "latest_change": _latest_change(mod_dir),
        "examples": examples,
        "installed_version": runtime_version,
        "installed_path": str(runtime_path) if runtime_path else None,
        "runtime_path_origin": (
            "workbench" if mod_type in ("snippets", "mplstyle", "rstyle")
            else "environment" if runtime_path else None
        ),
        "recorded_path": str(recorded_path) if recorded_path else None,
        "recorded_path_exists": recorded_path.exists() if recorded_path else None,
        "install_target": installed.get("target"),
        "install_method": install_method,
        "installed_at": installed.get("at"),
        "resolved_ref": resolved.get("ref_requested"),
        "resolved_sha": resolved.get("sha"),
        "fetched_at": resolved.get("fetched_at"),
        "verify_ok": verify.get("ok"),
        "verify_at": verify.get("last_run"),
        "verify_detail": verify.get("detail"),
        "version_relation": _version_relation(source, mod_type, runtime_version, status),
        "path_relation": relation,
        "path_match": path_match,
        "workbench": workbench,
        "overlaps": overlaps,
        "retain": retain,
        "alternatives": alternatives,
        "reference_available": status == "已装载",
    }


def build_inventory(root, state=None, config=None):
    root = Path(root)
    if state is None:
        if config is None:
            config, _ = load_runtime_config(root)
        state = vendor_file(root, config)
    state_data, state_mods, _ = _read_state(state, root, config)
    try:
        catalog = load_catalog(root)
    except (OSError, ValueError, TypeError):
        catalog = {}
    catalog_entries = {
        entry.get("id"): entry
        for entry in catalog.get("catalog", [])
        if isinstance(entry, dict) and entry.get("id")
    }
    task_names = {}
    for group in catalog.get("tasks", []):
        if not isinstance(group, dict) or not isinstance(group.get("tools"), dict):
            continue
        for mid in group["tools"]:
            task_names[mid] = str(group.get("name") or "")
    records = []
    for path in sorted(root.glob("*/mod.json")):
        if path.parent.name.startswith("_"):
            continue
        entry = catalog_entries.get(path.parent.name, {})
        records.append(_build_record(
            path,
            state_mods if state_data is not None else None,
            entry,
            task_names.get(path.parent.name, ""),
            config,
        ))
    try:
        index = json.loads((root/"_capabilities.json").read_text("utf8"))
    except (OSError,ValueError):
        index = {}
    capabilities = index.get("capabilities") if isinstance(index,dict) else None
    for record in records:
        record["routes"] = [
            str(cap.get("title",""))+" → "+str(cap.get("default_entry",""))
            for cap in (capabilities if isinstance(capabilities,list) else [])
            if isinstance(cap,dict) and isinstance(cap.get("members"),list) and record["id"] in cap["members"]]
    return records


def inventory(root, state=None):
    return [
        (record["id"], record["status"], str(record["env"] or "通用"), record["summary"])
        for record in build_inventory(root, state)
    ]


def search_text(record):
    values = [
        record.get("id"), record.get("name"), record.get("summary"),
        record.get("env"), record.get("status"), record.get("source_url"),
        record.get("source_ref"), record.get("source_version"),
        record.get("installed_version"), record.get("source_path"),
        record.get("installed_path"), record.get("recorded_path"),
    ]
    values.extend(record.get("routes", ()))
    values.extend(record.get("workbench", ()))
    values.extend(record.get("overlaps", ()))
    values.append(record.get("retain"))
    for alternative in record.get("alternatives", ()):
        values.extend((alternative.get("label"), alternative.get("detail")))
    return " ".join(str(value) for value in values if value)


def _environment_line(record):
    env = record.get("env")
    if not env:
        return "通用/模板"
    return {"r": "R", "figkit": "figkit", "omicverse": "omicverse"}.get(env, str(env))


def _source_line(record):
    parts = [str(record.get("source_kind") or "未标注")]
    if record.get("source_url"):
        parts.append(record["source_url"])
    if record.get("source_ref"):
        parts.append("ref " + record["source_ref"])
    if record.get("source_sha") and record.get("source_sha") != record.get("source_ref"):
        parts.append("sha " + record["source_sha"])
    return " · ".join(parts)


def _template_line(record):
    present = record.get("templates", [])
    declared = record.get("declared_templates", [])
    if not present and not declared:
        return "无本地模板（包、色板或文档型）"
    parts = [f"{len(present)} 个模板文件（清单声明 {len(declared)}）"]
    missing = [Path(item).name for item in record.get("missing_templates", [])]
    extra = [Path(item).name for item in record.get("extra_templates", [])]
    if missing:
        parts.append("缺少声明文件 " + " / ".join(missing))
    if extra:
        parts.append("实际另含 " + " / ".join(extra))
    return "；".join(parts)


def _verify_line(record):
    if not record.get("verify_detail"):
        return "未记录校验结果"
    state = "通过" if record.get("verify_ok") is True else (
        "失败" if record.get("verify_ok") is False else "未完成"
    )
    when = f" · {record['verify_at']}" if record.get("verify_at") else ""
    return f"{state}{when} · {record['verify_detail']}"


def render_detail(record):
    lines = [
        f"{record['name']}  ·  {_environment_line(record)}  ·  {record['purpose']}  ·  {record['status']}",
    ]
    if record.get("summary"):
        lines.extend((record["summary"], ""))
    lines.append("版本与源码")
    lines.append("· 上游声明 · " + _source_line(record))
    lines.append(f"· 本地源码 · {record['source_path']}")
    lines.append(f"· 源码内容 · {_template_line(record)}")
    if record.get("latest_change"):
        lines.append(f"· 最近修改 · {record['latest_change']}")
    actual_version = record.get("installed_version")
    lines.append(f"· 实际版本 · {actual_version or '未检测到包版本'}")
    lines.append(f"· 版本对照 · {record['version_relation']}")
    runtime_path = record.get("installed_path")
    origin = "工作台源码" if record.get("runtime_path_origin") == "workbench" else "环境运行包"
    if runtime_path:
        lines.append(f"· 实际路径 · {runtime_path}（{origin}）")
    else:
        lines.append("· 实际路径 · 未检测到")
    recorded = record.get("recorded_path")
    if recorded:
        exists = "在位" if record.get("recorded_path_exists") else "不存在"
        lines.append(f"· 状态源码 · {recorded}（{exists}）")
    else:
        lines.append("· 状态源码 · 未记录")
    lines.append(f"· 路径对照 · {record['path_relation']}")
    if record.get("installed_at"):
        lines.append(f"· 装载记录 · {record['installed_at']}"
                     + (f" · {record['install_method']}" if record.get("install_method") else ""))
    if record.get("resolved_ref") or record.get("resolved_sha"):
        pin = []
        if record.get("resolved_ref"):
            pin.append("ref " + str(record["resolved_ref"]))
        if record.get("resolved_sha"):
            pin.append("sha " + str(record["resolved_sha"]))
        lines.append("· 状态溯源 · " + " · ".join(pin))
    lines.append(f"· 最近校验 · {_verify_line(record)}")
    lines.extend(("", "工作台接入"))
    for item in record.get("workbench", ()):
        lines.append("· " + item)
    reference = "@mod/" + record["id"] if record.get("reference_available") else "当前不可用"
    lines.append(f"· AI 草稿引用 · {reference}")
    lines.extend(("", "重叠与替代"))
    lines.extend("· 默认入口 · "+value for value in record.get("routes",()))
    for item in record.get("overlaps", ()):
        lines.append("· 重叠 · " + item)
    lines.append("· 保留 · " + record["retain"])
    alternatives = record.get("alternatives", ())
    if alternatives:
        for item in alternatives:
            lines.append(f"· 替代 · {item['label']} · {item['detail']}")
    else:
        lines.append("· 替代 · 无同用途入口")
    return "\n".join(lines)
