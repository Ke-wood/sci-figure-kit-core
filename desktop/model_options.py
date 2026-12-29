"""Serializable design choices for numeric and categorical predictors."""
from itertools import combinations

ADVANCED = ("ols","logistic","cox")


def predictors(method,names):
    return names[2 if method=="cox" else 1:]


def levels(table,name):
    i = table["headers"].index(name)
    return sorted({r[i].strip() for r in table["rows"] if r[i].strip()})


def defaults(table,method,names):
    refs = {}
    for name in predictors(method,names):
        if name not in table["headers"]:
            continue
        values = levels(table,name)
        try:
            for v in values:
                float(v)
        except ValueError:
            refs[name] = values[0]
    options = dict(references=refs,interactions=[],robust=False)
    if method=="logistic":
        options.update(folds=0,reps=500,seed=42)
    return options


def validate(method,names,options):
    selected = predictors(method,names)
    fields = {"references","interactions","robust"}
    if method=="logistic" and isinstance(options,dict) and "folds" in options:
        fields.update(("folds","reps","seed"))
        if (type(options["folds"])!=int or options["folds"] not in (0,*range(2,11)) or
                type(options.get("reps"))!=int or not 200<=options["reps"]<=5000 or
                type(options.get("seed"))!=int or not 0<=options["seed"]<=2147483647):
            raise ValueError("请检查验证折数、Bootstrap 次数和随机种子")
    if (method not in ADVANCED or not isinstance(options,dict)
            or set(options)!=fields
            or not isinstance(options["references"],dict)
            or any(k not in selected or not isinstance(v,str) or not v for k,v in options["references"].items())
            or type(options["robust"])!=bool or method=="cox" and options["robust"]
            or not isinstance(options["interactions"],list)):
        raise ValueError("模型选项与变量不匹配")
    pairs = options["interactions"]
    allowed = list(map(list,combinations(selected,2)))
    if len(pairs)>len(allowed) or any(p not in allowed for p in pairs) or len(set(map(tuple,pairs)))!=len(pairs):
        raise ValueError("请选择不同预测变量之间的两两交互")


def check_rows(table,options):
    refs = options["references"]
    for name,ref in refs.items():
        values = levels(table,name)
        j = table["headers"].index(name)
        if ref not in values or not 2<=len(values)<=12 or any(not r[j] for r in table["rows"]):
            raise ValueError(name+" 需 2–12 个无缺失类别，且必须包含原参照组")
    return [[("1" if k in refs else v) for k,v in zip(table["headers"],r)] for r in table["rows"]]
