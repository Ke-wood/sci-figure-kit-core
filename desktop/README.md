# Figure Studio · P2.0 交互原型

从 Core 仓库根目录在独立环境体验。已在 Windows、Python 3.14.5 下验证。原有 FigureStudio.cmd 继续启动 P1。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r desktop/requirements.txt
.venv\Scripts\python.exe -m unittest discover -s desktop
.venv\Scripts\python.exe desktop/studio.py
```

工作区选择课题中的项目，项目栏选择 Data 1、Graph 1 或 Summary。拖动分隔线调宽度，工具栏独立收起两栏和右侧栏。编辑 Data 1 的合成观测，查看 Mean ± SD 或 SEM 和样本量。默认每行独立，仅演示描述统计，重复不足时停止绘图。AI 面板按项目保存会话内草稿，只在 PATH 查找 CLI，没有启动模型、读凭据或发送数据。数据编辑与草稿只在当前进程保留。关闭时有改动会提示。

## 桌面插件协议 figure-studio.ui/1

从“桌面插件”勾选“表格速览”后，面板与菜单命令一起启用。关闭时所有项目同步移除面板和命令。重启后保留开关。仅扫描 desktop/plugins/<id>/plugin.json，参见 [示例](plugins/table-info/plugin.json)。目录名和 id 相同，使用小写字母开头的短横线、数字、小写字母组合，最多 48 字符。title 和 command 只提供文字，fields 可选 project、rows、columns、missing，宿主根据当前项目填充。默认关闭，不接受额外字段、脚本、外部路径或可执行入口。

使用 Qt AppLocalDataLocation 下 FigureStudioPreview 的 ui-plugins-v1.json，独立于项目、科研 mod 和 dsh-plugin。损坏的开关文件保留原样并停用插件。桌面插件与科研 mod 不共用发现目录、清单、注册表、标识空间、启停状态或安装流程。当前没有第三方代码执行接口。后续若需调用科研能力，由宿主传递明确授权的操作请求与结果，两端不读取对方私有配置。重建桌面环境无需重新装配科研 mod。

后续项目持久化应当按稳定项目 ID 和修订号隔离后台结果。切换同名项目时保持草稿独立。保存或放弃只作用于来源项目，取消则留在原项目。
