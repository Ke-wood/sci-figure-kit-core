"""Offline SVG round trip using three local Mods and a second vector layer."""
from pathlib import Path
import json
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sci_figure_kit as kit


def run(root):
    root.mkdir()
    data = kit.table(["Group","Response"],[[n,v+d] for n,d in zip(["Control","Low","High"],[0,3,7])
        for v in [4,5,5,7,8,9,10,12]])
    result = kit.analyze(data,root/"statistics","describe","animal")
    original = (result/"estimates.csv").read_bytes()
    steps = [dict(id="sci-figure/bars",params=dict(width=.65)),dict(id="khroma/muted"),dict(id="ggpubfigs/flank")]
    src = kit.graph(result,root/"native",extensions=steps)
    xml = (src/"out.svg").read_text("utf8")
    assert "data-sfk-source" in xml and "sfk-axis-1-bar-1-group-1" in xml
    source_layer = kit.import_layer(src)
    assert source_layer["kind"]=="svg"
    changed = kit.edit_svg(source_layer,["sfk-axis-1-bar-1-group-1"],fill="#914455")
    assert "#914455" in changed["svg"]
    (root/"recolored.svg").write_bytes(kit.export_svg(changed))
    label = root/"label.svg"
    label.write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 44">
      <g id="legend"><rect id="swatch" x="4" y="8" width="12" height="12" rx="2" fill="#117733"/>
      <text id="caption" x="24" y="19" font-size="15">Label</text>
      <line id="rule" x1="4" x2="140" y1="29" y2="29" stroke="#008877"/></g></svg>""","utf8")
    edits = [dict(ids=["caption"],changes=dict(text="Pilot cohort",fill="#224455"))]
    kit.dispatch(dict(action="svg",source=str(label),dest=str(root/"vector"),edits=edits))
    layer = kit.import_layer(root/"vector",extent=(.01,.44,.80,.99))
    graph = kit.graph(result,root/"graph",extensions=steps+[dict(id="ggpubfigs/svg-text")],layers=[layer])
    assert "#24364B" in (graph/"graph.json").read_text("utf8")
    kit.remix(graph,root/"updated","Graph 1",edits=[dict(ids=["swatch"],changes=dict(fill="#112266"))])
    assert "112266" in (root/"updated/figure-studio.json").read_text("utf8")
    assert original==(result/"estimates.csv").read_bytes()
    print("OK native, SVG, edit, remix",flush=True)
    kit.layout([src,graph],root/"panels",height=96)
    kit.render_layout(root/"panels",root/"page")
    for stem in (graph/"out",root/"page/page"):
        svg = stem.with_suffix(".svg").read_text("utf8")
        assert "Pilot cohort" in svg and "sfk-layer-0-" in svg and "<image" not in svg
        pdf = stem.with_suffix(".pdf").read_bytes()
        assert pdf.startswith(b"%PDF") and not re.search(rb"/Subtype\s*/Image\b",pdf)
        assert stem.with_suffix(".png").stat().st_size>1000
        assert kit.import_layer(stem.with_suffix(".svg"))["kind"]=="svg"
    print("PASS SVG, PDF, PNG, Layout",flush=True)


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
