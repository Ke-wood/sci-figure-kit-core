# Mod 组合与扩展开发 · 2.5.3

## 工作台

选择一张表，在 Analyze 右侧箭头中选择兼容的分析，填写独立实验单位，按需勾选创建关联图。选中图后从 Graph 右侧箭头或「Mod 组合」进入。选择扩展、设置参数和分组，点「加入组合」。按列表顺序叠加，后面的设置对同一属性生效。列表为空时只应用当前项。勾选新建关联图形可以保留原图。直接改原图支持整次撤销和重做。

同一份统计可以生成多张图。示例中给每组加柱体、给 Low 加箱图，使用侧排空心点和虚线误差，再调整分类配色。分组横向偏移不会修改观测值。图层、配色、坐标轴和误差外观仍由原生编辑器接管。连续值横轴不会接收该分组预设。

## AI 和命令行

从 Core 用 figkit 的 Python 执行 `python -I figure.py discover`。查看 extensions.entries 和 issues。每行是一个独立的 `run` 请求。输入为 Group,Response 两列，假设每行代表一只独立动物。

```jsonl
{"action":"extend","source":"trial.csv","unit":"animal","extension":{"id":"sci-figure/summary","params":{"interval":"SD"}},"dest":"summary"}
{"action":"graph","source":"summary","dest":"bars","extensions":[{"id":"sci-figure/bars","params":{"width":0.7}},{"id":"khroma/muted"}]}
{"action":"remix","source":"bars","graph":"Graph 1","dest":"edited","extensions":[{"id":"sci-figure/box","groups":["Low"]},{"id":"ggpubfigs/flank","params":{"side":"right"}},{"id":"ggpubfigs/error","params":{"line":"dashed"}}]}
```

remix 修改指定图形后将项目另存到新目录，保持源表、分析、图形和 Layout 对象 ID。选择唯一名称或 ID，重开 edited 查看。使用 graph 时会直接渲染并生成 project 子目录。已有统计在重用前校验。每步可带 version 和 sha256 限定扩展版本。inspect 项目可读各对象的扩展记录，保存的是使用过的配置与来源，手动修改后以当前项目属性为准。停用扩展后已保存的原生属性仍然存在。渲染依旧需要相应的绘图后端。

## Mod 开发

在启用的 Mod 根目录、mod.json 旁新增 extensions.json。重新展开菜单即可发现。每个 Mod 使用唯一目录名，完整引用为目录名加斜线和局部 ID。元数据包含 schema、version 和 entries。下面是一个完整的图形扩展示例。

```json
{
  "schema":"sci-figure/extensions/1",
  "version":"1.0.0",
  "entries":[{
    "kind":"graph","id":"box-bars","label":"Bar + Box","methods":["describe"],
    "fields":{"width":{"type":"number","min":0.2,"max":1,"default":0.7,"label":"柱宽"}},
    "patch":{"add":["bar","box"],"widths":{"bar":{"param":"width"}}}
  }]
}
```

- fields 提供 choice、number、bool 控件。每项含 label、type 和 default。choice 另需 choices，number 另需 min、max。使用 {"param":"参数名"} 引用值。
- graph 的 methods 限定来源。分组描述图可以使用 add、remove、widths、split、palette，支持按 groups 选组。其他选项包括 view、style、fine 和 overlay。误差仍来自原分析。切换侧排会重设分布层位置，已有手动布局时建议新建关联图。图形扩展不会替换统计方法。
- analysis 使用 method 调用 Core 已注册的方法，用 options 绑定分析参数，参见 sci-figure 的 summary。复杂设计仍需完整设计表或上游项目。扩展清单只描述数据，不能执行安装命令、脚本或项目提供的代码。
- 单个 Mod 的声明冲突会隔离该 Mod 的扩展并列入 issues。版本与 SHA-256 用于追溯，无法替代对发布者的信任。发布前运行 Mods 的 scripts/check_mods.py 和 Core 的 scripts/check_extensions.py 新目录。

## 新算法和完全自定义图形

新计算函数可使用 `sci_figure_kit.Analyzer(key,version,layouts,fields,compute)`，通过 `run(data,dest,unit,**options)` 运行。函数接收表格与参数副本，返回 kit.table。Intervals 保留给定上下界，Long 或 Column 表示实际观测，按组生成描述统计。不得将估计值当成重复观测。保留原脚本，输出目录含原始输入、指纹、参数与 result，后者可直接传给 kit.graph。见 [可运行示例](../scripts/check_analyzer.py)。

SDK 回调只由调用者显式执行。新算法的输出可进入工作台，项目中的来源是派生表，原始输入变化后需要重新运行回调。若需要完整原生模型、实时重算、专属诊断面板，仍需实现相应的 Core 计算和显示代码。图形扩展的 patch.svg_text 支持 fill、font-family、font-weight、font-size，可处理导入 SVG 中的文字。详见 [矢量编辑](svg.md)。任意新坐标系与图元可以使用 [Hybrid Graph 或 Custom Renderer](adapters.md)。只剩 PNG 的历史图只能作为固定图像层，不能视作带数据的可编辑柱体。
