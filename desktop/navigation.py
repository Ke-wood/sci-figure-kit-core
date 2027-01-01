"""Session tabs and two independent project browsers."""
from PySide6.QtCore import Qt,QEvent,QSignalBlocker
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import (QTabWidget,QMenu,QToolButton,QLineEdit,QHBoxLayout,
                               QTreeWidgetItem,QTreeWidget,QWidget,QVBoxLayout,QLabel)

ROLE = Qt.ItemDataRole.UserRole
GROUPS = (("table","Data Tables"),("analysis","Analyses"),("graph","Graphs"),("layout","Layouts"))


class ObjectTabs(QTabWidget):
    def __init__(self,doc):
        super().__init__()
        self.doc = doc
        self.history = []
        self.setMovable(True)
        self.setTabsClosable(True)
        self.setDocumentMode(True)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabBar().setExpanding(False)
        self.tabBar().installEventFilter(self)
        self.tabCloseRequested.connect(self.dismiss)
        bar = self.tabBar()
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(self.context_menu)
        menu = QMenu(self)
        menu.aboutToShow.connect(lambda:self.populate(menu))
        self.list_button = QToolButton()
        self.list_button.setText("标签")
        self.list_button.setStyleSheet("QToolButton::menu-indicator {width:0;}")
        self.list_button.setToolTip("所有项目对象 · 点击重新打开")
        self.list_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.list_button.setMenu(menu)
        self.setCornerWidget(self.list_button)

    def clear(self):
        self.history.clear()
        super().clear()

    def setCurrentIndex(self,index):
        if 0<=index<self.count():
            self.setTabVisible(index,True)
        super().setCurrentIndex(index)

    def setCurrentWidget(self,page):
        self.setCurrentIndex(self.indexOf(page))

    def cycle(self,step):
        for n in range(1,self.count()):
            index = (self.currentIndex()+step*n)%self.count()
            if self.isTabVisible(index):
                self.setCurrentIndex(index)
                break

    def dismiss(self,index):
        if index<0 or not self.isTabVisible(index):
            return
        if sum(self.isTabVisible(i) for i in range(self.count()))<2:
            return
        self.history.append(self.widget(index).object_uid)
        self.history = self.history[-50:]
        self.setTabVisible(index,False)

    def reopen(self):
        while self.history:
            page = self.doc.pages.get(self.history.pop())
            if page is not None and not self.isTabVisible(self.indexOf(page)):
                self.setCurrentWidget(page)
                return

    def isolate(self,index):
        self.setCurrentIndex(index)
        for i in range(self.count()):
            if i!=index:
                self.dismiss(i)

    def binding(self,key,default):
        return getattr(self.window(),"bindings",{}).get(key,default)

    def populate(self,menu):
        menu.clear()
        menu.addAction("重新打开关闭的标签    "+self.binding("reopen","Ctrl+Shift+T"),self.reopen).setEnabled(bool(self.history))
        menu.addSeparator()
        for i in range(self.count()):
            page = self.widget(i)
            action = menu.addAction(self.tabText(i),lambda checked=False,p=page:self.setCurrentWidget(p))
            action.setCheckable(True)
            action.setChecked(self.isTabVisible(i))
            action.setToolTip(self.tabToolTip(i))

    def context_menu(self,pos):
        index = self.tabBar().tabAt(pos)
        if index<0:
            return
        self.setCurrentIndex(index)
        menu = QMenu(self)
        menu.addAction("重命名    F2",lambda:self.doc.manage("rename"))
        menu.addAction("复制对象",lambda:self.doc.manage("copy"))
        menu.addSeparator()
        menu.addAction("关闭标签    "+self.binding("close","Ctrl+W"),lambda:self.dismiss(index))
        menu.addAction("关闭其他标签",lambda:self.isolate(index))
        menu.addAction("重新打开关闭的标签",self.reopen).setEnabled(bool(self.history))
        menu.exec(self.tabBar().mapToGlobal(pos))
        menu.deleteLater()

    def eventFilter(self,watched,event):
        if (event.type()==QEvent.Type.MouseButtonRelease and
                event.button()==Qt.MouseButton.MiddleButton):
            self.dismiss(self.tabBar().tabAt(event.position().toPoint()))
            return True
        return super().eventFilter(watched,event)


class Browser(QTreeWidget):
    def __init__(self,title,placeholder,split):
        super().__init__()
        box = QWidget()
        box.setObjectName("browser")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(7,8,7,4)
        top = QHBoxLayout()
        label = QLabel(title)
        label.setObjectName("heading")
        top.addWidget(label,1)
        for text,tip,fn in (("＋","全部展开",self.expandAll),("−","全部折叠",self.collapseAll)):
            button = QToolButton()
            button.setText(text)
            button.setToolTip(tip)
            button.clicked.connect(fn)
            top.addWidget(button)
        layout.addLayout(top)
        self.search = QLineEdit()
        self.search.setMinimumWidth(60)
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(placeholder)
        self.search.textChanged.connect(self.filter)
        self.search.returnPressed.connect(self.first_match)
        layout.addWidget(self.search)
        self.empty = QLabel("未找到匹配项")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.hide()
        layout.addWidget(self.empty)
        self.setHeaderHidden(True)
        self.setIndentation(13)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setUniformRowHeights(True)
        layout.addWidget(self)
        split.addWidget(box)
        self.before_search = None
        shortcut = QShortcut("Esc",self.search)
        shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
        shortcut.activated.connect(self.search.clear)

    def groups(self):
        return [self.topLevelItem(i) for i in range(self.topLevelItemCount())]

    def filter(self,*_):
        words = self.search.text().casefold().split()
        if words and self.before_search is None:
            self.before_search = [g.isExpanded() for g in self.groups()]
        for i,group in enumerate(self.groups()):
            count = 0
            for j in range(group.childCount()):
                node = group.child(j)
                key = (node.text(0)+" "+node.toolTip(0)+" "+group.text(0)).casefold()
                match = all(word in key for word in words)
                node.setHidden(not match)
                count += int(match)
            group.setHidden(bool(words and not count))
            if words and count:
                group.setExpanded(True)
            elif not words and self.before_search and i<len(self.before_search):
                group.setExpanded(self.before_search[i])
        self.empty.setVisible(bool(words) and all(g.isHidden() for g in self.groups()))
        if not words:
            self.before_search = None

    def first_match(self):
        for g in self.groups():
            for i in range(g.childCount()):
                node = g.child(i)
                if not node.isHidden():
                    g.setExpanded(True)
                    self.setCurrentItem(node)
                    self.setFocus()
                    return


def rebuild(host,doc):
    from workbench import icon
    icons = {key:icon(key) for key,_ in GROUPS}
    tree = host.objects
    prior = getattr(tree,"owner",None)
    if prior:
        prior.tree_state = (tree.search.text(),tree.before_search or [g.isExpanded() for g in tree.groups()])
    tree.owner = doc
    query,expanded = getattr(doc,"tree_state",("",[True]*len(GROUPS)))
    with QSignalBlocker(tree),QSignalBlocker(tree.search):
        tree.clear()
        tree.search.setText(query)
        tree.before_search = None
        host.nav = []
        host.nodes = {}
        sections = {k:QTreeWidgetItem(tree,[name]) for k,name in GROUPS}
        for uid,item in doc.book.items.items():
            kind = "analysis" if item["kind"]=="adjustment" else item["kind"]
            node = QTreeWidgetItem(sections[kind],[item["name"]])
            node.setIcon(0,icons[kind])
            doc.tabs.setTabIcon(doc.tabs.indexOf(doc.pages[uid]),icons[kind])
            node.setData(0,ROLE,uid)
            node.setToolTip(0,doc.tabs.tabToolTip(doc.tabs.indexOf(doc.pages[uid])))
            host.nav.append(node)
            host.nodes[uid] = node
        for i,group in enumerate(sections.values()):
            group.setText(0,f"{GROUPS[i][1]}   {group.childCount()}")
            font = group.font(0)
            font.setBold(True)
            group.setFont(0,font)
            group.setExpanded(expanded[i])
        tree.filter()
    host.select_nav(doc.tabs.currentIndex())
