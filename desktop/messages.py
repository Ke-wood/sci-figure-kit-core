"""Local conversation records, separate from project versions and CLI sessions."""
import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path


def project_key(folder,identity):
    key = os.path.normcase(str(Path(folder).resolve()))+"\0"+identity
    return hashlib.sha256(key.encode()).hexdigest()


class Store:
    def __init__(self,path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, scope TEXT NOT NULL,
                    provider TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL,
                    created TEXT DEFAULT (datetime('now','localtime')));
                CREATE INDEX IF NOT EXISTS by_scope ON messages(project,scope,id);
            """)

    def connect(self):
        db=sqlite3.connect(self.path,timeout=1)
        db.row_factory=sqlite3.Row
        return db

    def append(self,project,scope,provider,question,answer):
        with closing(self.connect()) as db,db:
            db.execute("INSERT INTO messages(project,scope,provider,question,answer) VALUES (?,?,?,?,?)",
                       (project,scope,provider,question,answer))

    def read(self,project,scope,provider=None,limit=100):
        sql="SELECT * FROM messages WHERE project=? AND scope=?"
        args=[project,scope]
        if provider is not None:
            sql+=" AND provider=?"
            args.append(provider)
        with closing(self.connect()) as db:
            rows=db.execute(sql+" ORDER BY id DESC LIMIT ?",(*args,limit)).fetchall()
            return [dict(row) for row in reversed(rows)]

    def search(self,project,query):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                """SELECT * FROM messages WHERE project=? AND
                (instr(lower(question),lower(?)) OR instr(lower(answer),lower(?)))
                ORDER BY id DESC LIMIT 100""",(project,query,query))]

    def clear(self,project,scope):
        with closing(self.connect()) as db,db:
            db.execute("DELETE FROM messages WHERE project=? AND scope=?",(project,scope))
