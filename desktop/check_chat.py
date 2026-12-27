"""Explicit live smoke test. Only sends a fixed synthetic message."""
from PySide6.QtCore import QCoreApplication, QTimer
from assistant_cli import Cli

app=QCoreApplication([])
remaining={"claude","codex"}
jobs=[]
def finish(provider,pieces,answer,error):
    print(provider, "chunks",len(pieces), "OK" if "FIGURE_OK" in answer and not error else error[:210] or "no marker",flush=True)
    remaining.discard(provider)
    if not remaining:
        QTimer.singleShot(2700,app.quit)
for name in tuple(remaining):
    client=Cli()
    jobs.append(client)
    parts=[]
    client.text.connect(parts.append)
    client.done.connect(lambda a,e,n=name,p=parts:finish(n,p,a,e))
    client.start(name,"Reply exactly: FIGURE_OK 1 2 3 4 5. Do not use any tools.")
if remaining:
    app.exec()
for job in jobs:
    job.process.waitForFinished(3000)
