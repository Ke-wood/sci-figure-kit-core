"""Navigate object dependencies without changing the project tree or its drag IDs."""
from collections import defaultdict
from PySide6.QtWidgets import QHBoxLayout,QMenu,QToolButton
from methods import upstream_ids


def relatives(items,uid):
    parents,children = defaultdict(list),defaultdict(list)
    for key,item in items.items():
        plan = item.get("plan",{})
        sources = [item.get("source"),plan.get("design",{}).get("sheet"),*upstream_ids(plan)]
        sources.extend(p["graph"] for p in item.get("panels",[]))
        for source in dict.fromkeys(sources):
            if source in items:
                parents[key].append(source)
                children[source].append(key)

    def walk(edges):
        seen = {uid}
        queue = [uid]
        for key in queue:
            for other in edges[key]:
                if other not in seen:
                    queue.append(other)
                    seen.add(other)
        return queue[1:]
    return walk(parents),walk(children)


def populate(menu,host,direction):
    menu.clear()
    doc = host.active
    items = doc.book.items
    menu.addSection(items[doc.current]["name"].replace("&","&&"))
    keys = relatives(items,doc.current)[direction]
    if not keys:
        menu.addAction("没有关联对象").setEnabled(False)
    def jump(key):
        if host.active is doc and key in doc.pages:
            doc.tabs.setCurrentWidget(doc.pages[key])
    for key in keys:
        item = items[key]
        label = item["kind"].title()+"   ·   "+item["name"].replace("&","&&")
        menu.addAction(label,lambda checked=False,k=key:jump(k))


def install(host):
    row = QHBoxLayout()
    for index,title in enumerate(("↑ 来源","↓ 下游")):
        button = QToolButton()
        button.setText(title)
        button.setToolTip("查看当前对象的"+title[2:]+"，点击名称打开")
        menu = QMenu(button)
        menu.aboutToShow.connect(lambda m=menu,i=index:populate(m,host,i))
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        row.addWidget(button,1)
    host.objects.parentWidget().layout().insertLayout(2,row)
