# Figure Studio · P2.1 本地项目预览

从 Core 仓库根目录在独立环境体验。已在 Windows、Python 3.14.5 下验证。原有 FigureStudio.cmd 继续启动 P1。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r desktop/requirements.txt
.venv\Scripts\python.exe -m unittest discover -s desktop
.venv\Scripts\python.exe desktop/studio.py
```

## 本地项目

1. 在文件菜单新建项目（Ctrl+N），选择一个空目录。也可在合成样例上按 Ctrl+Shift+S 另存为新项目。合成样例自身只在当前会话保留。
2. 在 Data 1 选择左上角，用 Ctrl+V 粘贴从表格复制的组名和数值两列，不含表头。保留完整空行，分析时跳过。单独缺一项时提示行号。当前最多 5000 行、12 个绘图分组，按独立观测展示 Mean ± SD 或 SEM 和样本量。每组至少两个观测，尚未接入正式分析后端。
3. Ctrl+S 保存，Ctrl+O 选择项目目录。Ctrl+Shift+O 打开工作区，载入该目录下一级的所有 P2 项目。再次选择已打开项目会切回当前编辑，不重新加载。项目按绝对目录隔离，同名目录可并存。拖动分隔线调宽度，工具栏可独立收起各栏。
4. 每个项目的 figure-studio.json 包含数据、显示选项、AI 草稿、项目 ID 和版本，最大 4 MiB。分享文件前检查草稿和历史中的敏感内容。AI 面板只在 PATH 查找 CLI，未启动模型或发送数据。
5. 手动保存和自动保存都在替换前保存上一版到 history。文件菜单可将历史版本恢复到编辑区，确认后手动保存。所有合作写入端需通过 projects.write_project 持锁检查版本。若其他窗口已保存，当前修改会保留，可另存到空目录。手工直接修改文件的程序不会遵守该锁。P1 项目仍在旧版打开。

## 三个独立入口

- 设置保存面板可见性、字号、新表默认误差、首选 CLI 和自动保存偏好到 studio.ini。自动保存默认关闭，开启后仅对磁盘项目生效，在停止编辑约三秒后保存，包括 AI 草稿。已打开项目的统计定义不会随默认值改变。
- Plugin 中心控制桌面插件，和工具栏快捷菜单同步。
- Mod 中心从相邻 Mods 仓库或 Core 内置目录读取清单，展示科研后端装载状态。已装载且未被后端禁用的 Mod 可加入 AI 草稿引用列表，偏好单独保存到 mod-references.ini。此入口不安装、卸载或更改 P1 科研后端。登记为候选且无清单的条目不纳入计数。

## 桌面插件协议 figure-studio.ui/1

从“桌面插件”勾选“表格速览”后，面板与菜单命令一起启用。关闭时所有项目同步移除面板和命令。重启后保留开关。仅扫描 desktop/plugins/<id>/plugin.json，参见 [示例](plugins/table-info/plugin.json)。目录名和 id 相同，使用小写字母开头的短横线、数字、小写字母组合，最多 48 字符。title 和 command 只提供文字，fields 可选 project、rows、columns、missing，宿主根据当前项目填充。默认关闭，不接受额外字段、脚本、外部路径或可执行入口。

使用 Qt AppLocalDataLocation 下 FigureStudioPreview 的 ui-plugins-v1.json，独立于项目、科研 mod 和 dsh-plugin。损坏的开关文件保留原样并停用插件。桌面插件与科研 mod 不共用发现目录、清单、注册表、标识空间、启停状态或安装流程。当前没有第三方代码执行接口。后续若需调用科研能力，由宿主传递明确授权的操作请求与结果，两端不读取对方私有配置。重建桌面环境无需重新装配科研 mod。

后续项目持久化应当按稳定项目 ID 和修订号隔离后台结果。切换同名项目时保持草稿独立。保存或放弃只作用于来源项目，取消则留在原项目。
