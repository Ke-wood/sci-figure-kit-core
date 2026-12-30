"""Render candidate images from frozen inputs, in a single isolated worker."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from graph_worker import render


def whitespace(path):
    from PIL import Image,ImageChops
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        bounds = ImageChops.difference(rgb,Image.new("RGB",rgb.size,"white")).getbbox()
        if not bounds:
            return ["画面为空，请核对图层与数据"]
        x,y,r,b = bounds
        if max(x/rgb.width,y/rgb.height,1-r/rgb.width,1-b/rgb.height)>.25:
            return ["单侧留白超过画面的 25%，请复核边距"]
    return []


if __name__=="__main__":
    for i in range(len(json.loads(Path("layout.json").read_text("utf8"))["panels"])):
        part = Path.cwd()/str(i)
        try:
            render(part,json.loads((part/"appearance.json").read_text("utf8")),preview=lambda:False)
            hints = json.loads((part/"proof.json").read_text("utf8"))
            hints.extend(whitespace(part/"preview.png"))
            result = dict(index=i,hints=hints)
        except Exception as exc:
            result = dict(index=i,error=str(exc)[:300] or "无法生成预览")
        print(json.dumps(result),flush=True)
