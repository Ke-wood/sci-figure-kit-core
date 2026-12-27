"""Eligibility, recommendation precedence and local preference isolation."""
from pathlib import Path
import tempfile

import studio_policy as policy
import studio_data as sd

rows = sd.parse("x,y\n1,4\n2,1\n3,2\n4,6\n5,7")
base = dict(x="x", y="y", error="SEM", independent=True, domain="regression")
env = dict(figkit=True,drc=True)


def choose(**kw):
    return policy.resolve(rows,base,available=env,**kw)["chart"]


assert choose()=="fit"
personal=dict(chart="bar",mono=True,subject="private",independent=True,compare=True)
project=dict(chart="dot")
assert choose(personal=personal)=="bar"
assert choose(personal=personal,project=project)=="dot"
assert choose(personal=personal,project=project,manual="line")=="line"
with tempfile.TemporaryDirectory() as tmp:
    file=Path(tmp)/"pref.json"
    policy.save_defaults(personal,file)
    assert policy.load_defaults(file)==dict(chart="bar",mono=True)
    before=file.read_bytes()
    assert policy.resolve(rows,base,policy.load_defaults(file),project,"line",env)["mono"]
    assert file.read_bytes()==before
assert not policy.recommend(rows,base,available={})["choices"]
assert "dose" not in policy.recommend(rows,base,available={"figkit":True})["choices"]
assert not policy.recommend(rows,dict(base,independent=False),available=env)["choices"]
for change,manual in [({"design":"paired"},"dot"),({"group":"x"},"line"),
                      ({"compare":True},"fit"),({"identity":True},"fit"),
                      ({"design":"factorial"},"bar"),({"spread":"y"},"dose")]:
    try:
        policy.resolve(rows,dict(base,**change),manual=manual,available=env)
    except ValueError:
        continue
    raise AssertionError(change)
assert policy.recommend(rows,dict(base,domain="dose"),available=env)["choices"][0]=="dose"
print("Policy OK: environment, domain, personal, project, one-time override and six invalid requests")
