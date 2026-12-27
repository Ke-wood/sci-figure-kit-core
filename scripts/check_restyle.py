"""Visual-only revisions must not change fitted models or test families."""
import json
import tempfile
from pathlib import Path
import studio_data as sd
from studio_chart import compact_letters


def run(tmp):
    labels = list("ABC")
    letters = compact_letters(labels,[("A","B",.1),("B","C",.4),("A","C",.001)])
    assert len(letters["B"])==2
    rows = sd.parse("Group,Value\n01,1\n01,2\n01,3\n02,2\n02,3\n02,4\n03,11\n03,13\n03,14")
    opt = dict(x="Group",y="Value",group="",chart="dot",error="SEM",independent=True,
               compare=True,annotation="letters",english=True,yunit="mg/L")
    def make(tag,previous=None,**kw):
        dest=Path(tmp)/tag
        dest.mkdir()
        p=sd.preview(rows,dict(opt,**kw),dest,previous)
        audit=json.loads((p/"analysis.json").read_text("utf8"))
        print(tag,audit["reused"],audit["estimates_sha256"][:10],audit["comparisons_sha256"][:10],flush=True)
        return p,audit
    a,first=make("letters")
    assert "shared letters" in (a/"out.svg").read_text("utf8")
    b,second=make("brackets",a,mono=True,single=True,chart="bar",annotation="brackets")
    assert second["reused"] and not first["reused"]
    for name in ("estimates.csv","comparisons.csv"):
        assert (a/name).read_bytes()==(b/name).read_bytes()
    assert second["presentation"]["mono"] and not first["presentation"]["mono"]
    _,color=make("color",a,palette="okabe")
    assert color["reused"] and color["presentation"]["colors"]!=first["presentation"]["colors"]
    assert color["estimates_sha256"]==first["estimates_sha256"]
    assert color["comparisons_sha256"]==first["comparisons_sha256"]
    assert "Holm P" in (b/"out.svg").read_text("utf8")
    (b/"comparisons.csv").write_text("edited")
    c,fresh=make("changed",b)
    assert not fresh["reused"] and fresh["comparisons_sha256"]==first["comparisons_sha256"]
    rows[-1][-1]="25"
    _,changed=make("edit",c)
    assert not changed["reused"] and changed["comparisons_sha256"]!=first["comparisons_sha256"]
    for opts in (dict(paired=True),dict(repeated=True),dict(design="paired")):
        try:
            make("bad-"+next(iter(opts)),c,**opts)
        except ValueError as e:
            assert "配对" in str(e)
        else:
            raise AssertionError("correlated design accepted")
    try:
        make("invalid",a,identity=True)
    except ValueError as e:
        assert "1:1" in str(e)
    else:
        raise AssertionError("incomparable axes accepted")


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(tmp)
