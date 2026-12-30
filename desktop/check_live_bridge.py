"""Cross-process test of the public CLI against a running Studio. Synthetic data only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from linked import linked_sample


def wait(p):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(p.communicate,timeout=25)
        while not future.done():
            QTest.qWait(15)
        try:
            raw,err = future.result()
        except subprocess.TimeoutExpired:
            p.kill()
            raise
    return raw.decode("utf8"),err.decode("utf8","replace")


def run(host,python):
    doc = host.active
    doc.populate(linked_sample())
    graph = next(k for k,v in doc.book.items.items() if v["name"]=="Dot plot")
    doc.tabs.setCurrentWidget(doc.pages[graph])
    doc.side.setCurrentIndex(1)
    bridge = doc.chat.bridge
    bridge.mode.setCurrentIndex(1)
    bridge.canvas.setChecked(True)
    bridge.cross.setChecked(True)
    bridge.start.click()
    code = bridge.key
    assert code,bridge.note.text()
    cli = str(Path(__file__).resolve().parents[1]/"figure.py")
    def start(command,value):
        return subprocess.Popen([python,"-I",cli,command,value],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=dict(os.environ,SFK_SESSION=code,SCI_FIG_QT_PYTHON=sys.executable))
    def call(body=None,fail=False):
        p = start("live","state" if body is None else "-")
        if body:
            p.stdin.write(json.dumps(body).encode())
            p.stdin.flush()
            p.stdin.close()
            p.stdin = None
        raw,err = wait(p)
        assert bool(p.returncode)==fail,(raw[:300],err[-200:])
        return json.loads(raw)
    state = call()
    assert state["target"]==graph and state["writable"]
    print("PASS state",flush=True)
    req = dict(action="preview",revision=state["revision"],command=dict(op="graph",style=dict(title="Live study")))
    assert not call(req)["applied"]
    req["action"] = "apply"
    assert call(req)["applied"]
    assert doc.book.items[graph]["appearance"]["title"]=="Live study"
    assert "error" in call(req,True)
    print("PASS preview apply stale",flush=True)
    watcher = start("watch","5")
    QTest.qWait(2000)
    doc.graph_panel.travel("undo")
    raw,err = wait(watcher)
    states = [json.loads(line) for line in raw.splitlines()]
    assert len(states)>=2 and states[0]["context"]["graph"]["title"]=="Live study" and states[-1]["context"]["graph"]["title"]=="",(raw[:240],err)
    print("PASS watch human undo",flush=True)
    doc.tabs.setCurrentWidget(doc.pages[doc.book.lineage(graph)[0]])
    req = dict(action="apply",revision=call()["revision"],command=dict(op="analyze",
        extension=dict(id="sci-figure/anova"),unit="animal",graph=False))
    analysis = call(req)["target"]
    deadline = monotonic()+60
    while doc.running() and monotonic()<deadline:
        QTest.qWait(25)
    state = call()
    assert state["context"]["result_ready"] and "results" not in state["context"],state
    snapshot = doc.pages[analysis].snapshot
    call(dict(action="apply",revision=state["revision"],command=dict(op="new_graph",name="ANOVA figure")))
    state = call()
    assert state["context"]["lineage"][1]["id"]==analysis
    call(dict(action="apply",revision=state["revision"],command=dict(op="graph",view="bar")))
    from check_styles import settle
    settle(doc)
    assert doc.pages[analysis].snapshot==snapshot and doc.book.items[doc.current]["appearance"]["view"]=="bar"
    import base64
    view = call(dict(action="canvas",revision=call()["revision"]))
    assert base64.b64decode(view["png"]).startswith(b"\x89PNG")
    print("PASS analysis only, graph from result, restyle and canvas",flush=True)
    state = call()
    assert any(o["id"]==graph for o in state["context"]["canvases"])
    cmd = dict(op="batch",steps=[
        dict(target=graph,command=dict(op="graph",style=dict(title="Raw observations"))),
        dict(target=doc.current,command=dict(op="graph",style=dict(title="Analysis result")))])
    req = dict(action="preview",revision=state["revision"],command=cmd)
    assert len(call(req)["preview"]["diff"])==2
    assert call(dict(req,action="apply"))["applied"]
    assert doc.book.items[graph]["appearance"]["title"]=="Raw observations"
    assert call(dict(action="history"))["events"][0]["count"]==2
    assert call(dict(action="apply",revision=call()["revision"],command=dict(op="undo_batch")))["applied"]
    assert doc.pages[analysis].snapshot==snapshot
    assert doc.book.items[graph].get("appearance",{}).get("title","")==""
    print("PASS multi-object preview, apply, history and undo",flush=True)
    flow = dict(op="workflow",graphs=[dict(name="Shared result",view="bar")])
    req = dict(action="preview",revision=call()["revision"],command=flow)
    assert call(req)["preview"]["reuse"]
    assert "error" in call(dict(req,action="apply"),True)
    assert call(dict(req,action="review"))["queued"]
    assert doc.chat.pending["op"]=="workflow"
    bridge.stop()
    assert doc.chat.pending is None
    print("PASS workflow preview, manual review and disconnection",flush=True)
    assert "error" in call(fail=True)
    print("PASS disconnect",flush=True)


if __name__=="__main__":
    app = QApplication([])
    with tempfile.TemporaryDirectory() as tmp:
        host = Studio(tmp)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.show()
        try:
            run(host,sys.argv[1])
        finally:
            host.active.dirty = False
            host.close()
