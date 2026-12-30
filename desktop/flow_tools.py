"""Session workflow history and personal recipe actions."""
from copy import deepcopy
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QMenu,QInputDialog,QMessageBox
from batch_edit import fingerprint
from extensions import require
from linked import Book


def remember(chat,old,added,cmd):
    command = deepcopy(cmd)
    for graph in command["graphs"]:
        graph["name"] = graph["name"].strip()
    if "layout" in command:
        command["layout"]["name"] = command["layout"]["name"].strip()
    d = chat.doc
    names = {d.book.items[k]["name"] for k in added if d.book.items[k]["kind"]=="graph"}
    command["graphs"] = [g for g in command["graphs"] if g["name"].strip() in names]
    if "layout" in command:
        command["layout"]["columns"] = min(command["layout"]["columns"],len(names))
    chat.flows.append(dict(old=old,ids=list(added),end=fingerprint(d),command=command))
    del chat.flows[:-12]


def undo(chat):
    from actions import stamp
    d = chat.doc
    require(chat.flows,"当前会话没有可撤销的连续任务")
    entry = chat.flows[-1]
    require(chat.safe(stamp(d)) and fingerprint(d)==entry["end"],"项目已变化，请先撤销后续修改，保留人工编辑")
    require(not any(getattr(getattr(p,"job",None),"exporting",False) for p in d.pages.values()),
            "请等待导出完成")
    trial = Book(d.book.export(""))
    for uid in reversed(entry["ids"]):
        trial.remove(uid)
    with QSignalBlocker(d.tabs):
        d.tabs.setCurrentWidget(d.pages[entry["old"]])
        for uid in reversed(entry["ids"]):
            page = d.pages.pop(uid)
            d.graph_panel.waiting.pop(uid,None)
            if d.book.items[uid]["kind"]=="layout":
                page.job.stop()
            d.tabs.removeTab(d.tabs.indexOf(page))
            page.deleteLater()
            d.book.remove(uid)
            d.book.versions.pop(uid,None)
    chat.flows.pop()
    chat.pending = None
    chat.preview.setEnabled(False)
    chat.undo_record = None
    chat.undo.setEnabled(False)
    chat.bridge.bump()
    chat.journal.log("侧栏","undo_workflow",entry["ids"],len(entry["ids"]))
    d.refresh()
    d.structure.emit()
    d.mark()
    chat.status.setText("已撤销整次任务，导出的文件保持不变")


def menu(chat):
    import flow_templates as templates
    from workflow import preview
    from PySide6.QtGui import QCursor
    d = chat.doc
    root = chat.window().prefs.path.parent
    popup = QMenu(chat)
    save = popup.addAction("收藏上次流程…")
    revert = popup.addAction("撤销整次任务…")
    save.setEnabled(bool(chat.flows))
    revert.setEnabled(bool(chat.flows))
    popup.addSeparator()
    try:
        actions = {popup.addAction(n.replace("&","&&")):n for n in templates.names(root)}
        if not actions:
            popup.addAction("尚无个人模板").setEnabled(False)
        action = popup.exec(QCursor.pos())
        if not action:
            return
        if action==save:
            name,ok = QInputDialog.getText(chat,"收藏个人流程","模板名（保存对象名和参数，不保存来源表内容）")
            if ok:
                templates.save(root,name.strip(),chat.flows[-1]["command"])
                chat.status.setText("已收藏个人流程")
        elif action==revert:
            ids = chat.flows[-1]["ids"]
            msg = f"撤销本次新增的 {len(ids)} 个项目对象？导出文件不受影响。"
            if QMessageBox.question(chat,"撤销连续任务",msg,QMessageBox.StandardButton.Yes |
                                    QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                undo(chat)
        elif action in actions:
            require(not chat.pending,"请先处理已有建议")
            recipe = templates.load(root,actions[action])
            cmd = templates.instantiate(recipe,[o["name"] for o in d.book.items.values()])
            chat.pending = preview(d,cmd)
            chat.pending["origin"] = "个人模板"
            chat.preview.setEnabled(True)
            chat.preview_change()
    except Exception as exc:
        chat.status.setText(str(exc))
    finally:
        popup.deleteLater()
