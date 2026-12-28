"""Restore local project identities and view state after a normal exit."""
import json
from pathlib import Path

from PySide6.QtCore import QSignalBlocker

KEY = "session/openProjects"


def local(path):
    if not path.is_absolute() or path.anchor.startswith(("//","\\")):
        return False
    if path.drive:
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(path.anchor)==3
    return True


def capture(doc):
    tabs = doc.tabs
    order = [tabs.widget(i).object_uid for i in range(tabs.count())]
    visible = [uid for i,uid in enumerate(order) if tabs.isTabVisible(i)]
    views = {}
    for uid,page in doc.pages.items():
        state = getattr(page,"viewport_state",None)
        if state:
            views[uid] = [state.zoom,*state.offset]
    return dict(path=str(doc.folder),identity=doc.live.identity,order=order,
                visible=visible,current=doc.current,views=views)


def save(host):
    if not host.options.value("session/enabled",True,type=bool):
        host.options.remove(KEY)
        return
    entries = [capture(doc) for doc in host.projects.values()
               if doc.folder and doc.live and local(doc.folder)]
    host.options.setValue(KEY,json.dumps(dict(projects=entries,active=str(host.active.folder))))


def restore_tabs(doc,entry):
    tabs = doc.tabs
    def known(key):
        raw = entry.get(key)
        if not isinstance(raw,list):
            return []
        return list(dict.fromkeys(uid for uid in raw if isinstance(uid,str) and uid in doc.pages))
    order = known("order")
    visible = known("visible")
    current = entry.get("current")
    if current not in visible:
        current = visible[0] if visible else doc.current
    with QSignalBlocker(tabs):
        for i,uid in enumerate(order):
            tabs.tabBar().moveTab(tabs.indexOf(doc.pages[uid]),i)
        tabs.setCurrentWidget(doc.pages[current])
        if visible:
            for uid,page in doc.pages.items():
                tabs.setTabVisible(tabs.indexOf(page),uid in visible)
        tabs.history.clear()
    views = entry.get("views")
    if isinstance(views,dict):
        for uid,v in views.items():
            state = getattr(doc.pages.get(uid),"viewport_state",None)
            if (state and isinstance(v,list) and len(v)==3 and
                    all(type(n) in (float,int) and -100000<=n<=100000 for n in v)
                    and .25<=v[0]<=8):
                state.zoom,state.offset = v[0],tuple(v[1:])
                state.refresh()
    doc.refresh()


def restore(host):
    if not host.options.value("session/enabled",True,type=bool):
        return
    try:
        saved = json.loads(host.options.value(KEY,"{}"))
    except (ValueError,TypeError,RecursionError):
        return
    if not isinstance(saved,dict) or not isinstance(saved.get("projects"),list):
        return
    skipped = 0
    active = None
    for entry in saved["projects"]:
        if not isinstance(entry,dict) or not isinstance(entry.get("path"),str):
            continue
        path = Path(entry["path"])
        try:
            if not local(path) or path.resolve(strict=True)!=path:
                raise ValueError("目录已变动")
            identity = entry.get("identity")
            if not isinstance(identity,str) or not identity:
                raise ValueError("缺少项目身份")
            host.open_path(path,expected=identity)
            doc = host.projects[path]
            restore_tabs(doc,entry)
            if str(path)==saved.get("active"):
                active = doc
        except (OSError,ValueError,RuntimeError):
            skipped += 1
    if active:
        host.workspace.setCurrentItem(active.node)
    host.rebuild_nav(host.active)
    host.zoom_strip.show_page(host.active.tabs.currentWidget())
    if skipped:
        host.statusBar().showMessage(f"跳过 {skipped} 个项目，目录、内容或项目身份已变化，请手动打开")
