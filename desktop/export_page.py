"""Render an existing layout without opening a workspace or running analyses."""
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from PySide6.QtWidgets import QApplication
from layout_job import inputs
from layout_output import compose
from linked import Book
from methods import prepare_input
from receipts import restore
from projects import read_project


def run(source,dest,formats,page):
    path = Path(source)
    data = read_project(path.parent if path.is_file() else path)[0]
    book = Book(deepcopy(data))
    pages = {}
    layouts = [o for o in data["objects"] if o["kind"]=="layout" and
               (not page or page in (o["id"],o["name"]))]
    if len(layouts)!=1:
        raise ValueError("请指定唯一 Layout ID")
    item = layouts[0]
    refs = {book.items[p["graph"]]["source"] for p in item["panels"]}
    with ExitStack() as stack:
        for o in data["objects"]:
            if o["id"] in refs and o.get("plan"):
                table = book.items[o["source"]]
                req = prepare_input(table,o["plan"],items=book.items)
                tmp = TemporaryDirectory()
                stack.enter_context(tmp)
                restore(o["snapshot"],req,table["id"],Path(tmp.name))
                pages[o["id"]] = SimpleNamespace(snapshot=True,tmp=tmp,job=None)
        folder = Path(stack.enter_context(TemporaryDirectory()))
        inputs(SimpleNamespace(book=book,pages=pages),item,folder)
        for ext in json.loads(formats):
            subprocess.run([os.environ["SCI_FIG_PYTHON"],"-I","-X","utf8",
                            str(HERE/"layout_render.py"),ext],cwd=folder,check=True)
            shutil.copyfile(compose(folder,item,ext),Path(dest)/("page."+ext))
        shutil.copyfile(folder/"warnings.json",Path(dest)/"warnings.json")


if __name__=="__main__":
    app = QApplication([])
    run(*sys.argv[1:])
