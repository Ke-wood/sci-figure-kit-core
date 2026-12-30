# SVG 图层和对齐 · 2.5.4

## 工作台

- 单独改图用「文件 → 编辑独立 SVG 副本…」，保存到新文件。
- 打开已有图，在右侧选择「SVG 与自定义图层… → 导入 SVG / PNG…」。优先选择 SVG。左、右、下、上定义放置范围，默认按轴区域的比例坐标，保留长宽比。设置图层可见性、不透明度和层次后可继续编辑 SVG 元素。
- 点击预览图元或在树中选择。Ctrl 多选，拖动调整位置。可设置填充、描边、线宽、文字、字号、字体、可见性和不透明度。矩形宽高与圆半径可调。位移使用 SVG 单位，旋转和缩放围绕画布中心，在有父级变换时使用父级坐标。填充或描边可设 none。线条和转曲文字只能按图形编辑。
- 选同一父组下的元素成组，选组可拆组。图层顺序按钮在同级内调整。编辑器内可撤销重做，确认外层对话框后整次修改可通过 Graph 历史撤销。导出独立 SVG 时仅写入图层自身，外层放置范围与整体透明度属于宿主图形。
- 「设置 → 画布编辑」中的辅助线与吸附分别保存，默认都开启。可仅显示对齐提示，或仅吸附，或全部关闭。Alt 拖动临时跳过。原生文字、图例、显著性标注、SVG 元素、Layout 面板和已有标注拖动共用设置。辅助线不参与出版导出。

## AI 与 SDK

先用 `python -I figure.py inspect 图层.svg` 查看局部元素 ID。命令行的 run 请求每次传一条 JSON。路径相对调用工作目录。下例假定源文件有 caption 文字和 swatch 矩形，目标为另存的新目录。

```jsonl
{"action":"svg","source":"label.svg","dest":"vector","edits":[{"ids":["caption"],"changes":{"text":"Pilot cohort","fill":"#224455"}}]}
{"action":"graph","source":"statistics","dest":"graph","imports":[{"source":"vector","options":{"extent":[0.01,0.44,0.80,0.99]}}],"extensions":[{"id":"ggpubfigs/svg-text"}]}
{"action":"remix","source":"graph","graph":"Graph 1","dest":"updated","edits":[{"layer":0,"ids":["swatch"],"changes":{"fill":"#112266","width":14}}]}
```

remix 的 layers 接受新增图层文件路径或带 source、options 的对象。处理顺序为加载、编辑、应用 Mod，保留原结果和 Layout 引用。layer 是从零开始的自定义图层位置。修改属性使用 set，也可用 group、ungroup、raise、lower。ggpubfigs/svg-text 修改所有可见 SVG 图层的可编辑文字颜色。

```python
from pathlib import Path
import sci_figure_kit as kit

layer = kit.import_layer("label.svg", extent=(0.01, 0.44, 0.80, 0.99))
print(kit.svg_elements(layer))
layer = kit.edit_svg(layer, ["caption"], text="Pilot cohort", fill="#224455")
with Path("edited.svg").open("xb") as out:
    out.write(kit.export_svg(layer))
kit.graph(Path("statistics"), "annotated", layers=[layer])
```

kit.svg_layer 接受 UTF-8 字节或文本。kit.import_layer 接受单个文件或输出目录，按 out、figure、page 查找，优先 SVG，再查 PNG。SVG 如含不支持的特性请先显式简化，避免静默栅格化。单图和 Layout 导出优先 SVG，同时保留 PDF、PNG。原图内嵌的位图和原生热图等栅格内容不因导出为 SVG 而自动矢量化。

## 数据与保真边界

- 支持基础图元、路径、分组、内联纯色样式、普通文本、局部图元引用、矩形裁剪、常用变换以及工作台导出的纯矢量组图。SVG 至多 4 MB、16000 个元素、48 层嵌套，单个路径至多 100000 字符。
- 暂不导入脚本、外部资源、嵌入图片、复杂 CSS、渐变、蒙版、滤镜、复杂裁剪及多段 tspan。Qt 编辑预览与出版渲染对字体替代、倾斜文字、重叠组透明度和裁剪的表现可能有差异。请检查导出的实际文件。
- 原生 Graph 导出的 SVG 含方法标记、结果指纹，支持的柱体、误差和点等含可检索 ID。指纹用于比对来源，无法恢复实验记录。把 SVG 当作图层导入后只保留图形，后续不会自动同步外部源文件。涉及统计数值、误差定义或实验单位的修改要回到源表和分析。编辑数据图元的几何形状可能改变其视觉含义。
- 可执行验收使用 `python -I scripts/check_svg.py 新目录`，示例数据为模拟数据。
