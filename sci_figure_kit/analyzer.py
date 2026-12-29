"""Explicit SDK contract for trusted computations outside native Analyze."""
from copy import deepcopy
from pathlib import Path
import hashlib
import inspect

from extensions import params,require,validate_trace
from linked import validate_links
from operations import output,dump,analyze
from sheet_formats import FORMATS


class Analyzer:
    """An SDK-only callback producing a validated working table and an analysis result."""
    def __init__(self,key,version,layouts,fields,compute):
        self.compute = compute
        self.key = key
        self.version = version
        self.layouts = list(layouts)
        self.fields = deepcopy(fields)
        require(self.layouts and set(self.layouts)<=FORMATS.keys() and callable(compute))
        self.stamp(params(self.describe(),{}),"sample")

    def describe(self):
        return dict(id=self.key,version=self.version,layouts=self.layouts.copy(),fields=deepcopy(self.fields),
                    outputs=["Intervals","Long","Column"])

    def stamp(self,values,unit):
        file = inspect.getsourcefile(self.compute)
        require(file and Path(file).is_file(),"请将自定义分析函数保存在可追溯的本地 Python 源文件中")
        digest = hashlib.sha256(Path(file).read_bytes()).hexdigest()
        stamp = dict(id=self.key,version=self.version,params=values,unit=unit,sha256=digest)
        validate_trace([stamp])
        return stamp

    def run(self,data,dest,unit,**options):
        require(isinstance(unit,str) and unit.strip() and len(unit)<=100 and unit.isprintable())
        validate_links(dict(objects=[data],draft=""))
        require(data.get("layout","Long") in self.layouts,"输入表型不兼容")
        values = params(self.describe(),options)
        stamp = self.stamp(values,unit)
        with output(dest) as root:
            dump(root/"input.json",data)
            derived = self.compute(deepcopy(data),deepcopy(values))
            require(derived.get("layout") in self.describe()["outputs"],"需返回标准表格")
            validate_links(dict(objects=[derived],draft=""))
            method = "intervals" if derived["layout"]=="Intervals" else "describe"
            analyze(derived,root/"result",method,unit,_trace=[stamp])
            dump(root/"manifest.json",dict(extension=stamp,input_sha256=hashlib.sha256(
                (root/"input.json").read_bytes()).hexdigest(),result_sha256=hashlib.sha256(
                (root/"result/result.json").read_bytes()).hexdigest()))
        return Path(dest)/"result"
