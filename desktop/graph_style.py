"""Presentation only. No statistical parameters or filesystem references."""
import re
from methods import MODEL_SCRIPTS
from publication_spec import validate_publication
from canvas_spec import validate_canvas
from graph_axes import validate_axis
from methods import EXPRESSION, GROUP_EFFECTS, VIEWS, THEMES, PAIR_EFFECTS

LIMITS = {"width":(50,300), "cap":(0,12), "rise":(-10,50), "spacing":(0,25),
          "offset":(-30,30), "opacity":(5,70)}


REGRESSION_VIEWS = {"prediction":"Prediction · 95% intervals","estimates":"Coefficients · 95% CI",
                    "residuals":"Residuals vs fitted","influence":"Cook’s distance"}
RESULT_VIEWS = {
    "km":{"km":"Kaplan–Meier · 95% CI + risk table"},
    "cox":{"hr":"Hazard ratios · 95% CI"},
    "roc":{"roc":"ROC · Youden","auc":"AUC · 95% CI"},
    "ols":{**REGRESSION_VIEWS,"qq":"Normal Q–Q"},
    "logistic":{**REGRESSION_VIEWS,"prediction":"Probability · 95% CI","estimates":"Odds ratios · 95% CI",
                "model_roc":"ROC · Bootstrap AUC","calibration":"Calibration · Wilson 95% CI"},
    "partial":{"adjusted":"Partial correlation · 95% CI"},
    **dict.fromkeys(EXPRESSION,{"labelled":"Volcano · labels","plain":"Volcano · points","ma":"MA plot"}),
    "volcano":{"labelled":"Volcano · labels","plain":"Volcano · points"},
    "joint":{"joint_heat":"Contrast heatmap","effects":"Effect forest · 95% CI",
             "upset":"UpSet · exact intersections","venn":"Venn · 2–3 contrasts"},
    "expr_qc":{"de_heat":"Differential heatmap","sample_corr":"Sample correlation",
               "distribution":"Expression distribution","sample_pca":"Sample PCA"},
    "forest":{"random":"Random effects · DL","fixed":"Fixed effect"},
    "ora":{"bubbles":"Dot plot · CI","bars":"Bar plot · CI"},
    "gsea":{"nes":"NES · FDR","curve":"Running ES · top term"},
    "enrich":{"bubbles":"Dot plot · CI","bars":"Bar plot · CI"},
    "pca":{"scores":"Scores","biplot":"Biplot","score_points":"Points only","loadings":"Loadings","scree":"Scree plot · 95% CI"},
    **dict.fromkeys(("pearson","spearman"),{"matrix":"Correlation · CI ≤ 7 variables",
                                            "coefficients":"Coefficients"})
}


def dimensions(method):
    if method in (*MODEL_SCRIPTS,"joint","expr_qc","gsea","factorial","pearson","spearman","cluster","pca"):
        return {}
    if method in ("forest","enrich","ora"):
        return {"x":"X · 效应" if method=="forest" else "X · 命中比例"}
    if method in EXPRESSION+("volcano",):
        return {"x":"X · log₂FC","y":"Y · −log₁₀ q"}
    if method=="intervals":
        return {"x":"X · 区间"}
    if method in ("dose","fit"):
        return {"x":"X · log" if method=="dose" else "X","y":"Y"}
    axes = {"y":"Y"}
    if method in GROUP_EFFECTS:
        axes["x2"] = "B · X 差值"
    if method in PAIR_EFFECTS:
        axes["y2"] = "B · Y 差值"
    return axes


def validate_fine(fine):
    def color(c):
        return isinstance(c,str) and re.fullmatch("#[0-9a-fA-F]{6}",c)
    if not isinstance(fine,dict):
        raise ValueError("精修参数无效")
    validate_canvas(fine)
    for key,value in fine.items():
        if key=="native":
            from native_layers import validate
            validate(value)
            continue
        if key=="hybrid":
            from hybrid import validate
            validate(value)
            continue
        if key=="composition":
            from composition import validate
            validate(value)
            continue
        if key=="labels":
            from canvas_format import validate_labels
            validate_labels(value)
            continue
        if key=="group_legend" and type(value)==bool:
            continue
        if key=="layers":
            if not isinstance(value,dict) or any(not isinstance(n,str) or not n or
                    not isinstance(v,list) or len(v)>7 or any(k not in ("bar","points","box","density","half","no_center","no_error") for k in v)
                    or len(v)!=len(set(v)) or ("half" in v and "density" not in v) for n,v in value.items()):
                raise ValueError("无效的分组图层")
            continue
        if key=="press":
            from press import validate_press
            validate_press(value)
            continue
        if key=="spread":
            from press import SPREAD
            if value not in SPREAD:
                raise ValueError("无效的图示误差定义")
            continue
        if key=="publication":
            validate_publication(value)
            continue
        if key in ("symbols","moves"):
            continue
        if key=="axes" and isinstance(value,dict) and set(value)<={"x","y","x2","y2"}:
            for spec in value.values():
                validate_axis(spec)
        elif key=="colors" and isinstance(value,dict) and all(
                isinstance(k,str) and color(c) for k,c in value.items()):
            continue
        elif key=="ink" and color(value):
            continue
        elif key=="line" and value in ("solid","dashed","dotted"):
            continue
        elif key=="posthoc" and type(value) is bool:
            continue
        elif key in LIMITS and type(value) is int and LIMITS[key][0]<=value<=LIMITS[key][1]:
            continue
        else:
            raise ValueError("精修参数无效")

BASIC = {"dot":"Dot plot","bar":"Bar plot"}
COLORS = {
    "color": ("#0072B2","#D55E00","#008365","#995486","#866800","#48556C"),
    "muted": ("#365D78","#B05542","#31746A","#866888","#89652F","#626672"),
    "mono": ("#31363A",)*6,
}


def views(method):
    if method in RESULT_VIEWS:
        return RESULT_VIEWS[method]
    if method in GROUP_EFFECTS:
        return VIEWS
    if method in ("oneway","welch_anova","paired","welch"):
        return BASIC
    return {}


def defaults(plan):
    method = plan.get("method")
    return dict(view=plan.get("view",next(iter(views(method)),"original")),
                theme=plan.get("theme","color"),title="",font=100,stroke=100,marker=100,
                grid=method not in ("pair_py","pair_r","kruskal","wilcoxon","friedman","factorial"))


def validate_style(style):
    if (not isinstance(style,dict) or set(style)-{"fine"}!=set(defaults({}))
            or style["view"] not in (*VIEWS,*BASIC,*(v for choices in RESULT_VIEWS.values() for v in choices),"original")
            or style["theme"] not in tuple(THEMES)
            or type(style["grid"]) is not bool or not isinstance(style["title"],str)
            or len(style["title"])>64 or not style["title"].isprintable()
            or any(type(style[k]) is not int or not 60<=style[k]<=160 for k in ("font","stroke","marker"))):
        raise ValueError("图形属性无效")
    validate_fine(style.get("fine",{}))


def resolve(obj,plan):
    style = obj.get("appearance") or defaults(plan)
    if style["view"]=="venn" and len(plan.get("joint",{}).get("sources",[]))>3:
        return dict(style,view="upset")
    if style["view"] not in views(plan.get("method")):
        style = dict(style,view=defaults(plan)["view"])
    return style
