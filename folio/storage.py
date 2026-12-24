"""SQLite transactions for the single shared collection."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class CollectionError(ValueError):
    """Safe, user-facing validation error."""


class Store:
    def __init__(self, path: Path, demo: bool):
        self.path = path
        self.demo = demo

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS docs(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, body TEXT,
                sample INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS cases(
                id INTEGER PRIMARY KEY AUTOINCREMENT, q TEXT UNIQUE, target INTEGER)""")
            if "id" not in {row["name"] for row in db.execute("PRAGMA table_info(cases)")}:
                db.execute("ALTER TABLE cases RENAME TO previous_cases")
                db.execute("""CREATE TABLE cases(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, q TEXT UNIQUE, target INTEGER)""")
                db.execute("INSERT INTO cases SELECT rowid,q,target FROM previous_cases")
                db.execute("DROP TABLE previous_cases")
            # Upgrade the original database without assuming ids 1–9 are always samples.
            if "sample" not in {row["name"] for row in db.execute("PRAGMA table_info(docs)")}:
                db.execute("ALTER TABLE docs ADD COLUMN sample INTEGER NOT NULL DEFAULT 0")
                for name, body in self.demo_data()["documents"]:
                    db.execute("UPDATE docs SET sample=1 WHERE name=? AND body=?", (name, body))
            db.execute("CREATE TABLE IF NOT EXISTS revisions(docs INTEGER, labels INTEGER)")
            if not db.execute("SELECT 1 FROM revisions").fetchone():
                db.execute("INSERT INTO revisions VALUES (0,0)")
                if self.demo and not db.execute("SELECT 1 FROM docs").fetchone():
                    data = self.demo_data()
                    ids = {}
                    for number, doc in enumerate(data["documents"], 1):
                        ids[number] = db.execute(
                            "INSERT INTO docs(name,body,sample) VALUES (?,?,1)", doc
                        ).lastrowid
                    db.executemany(
                        "INSERT INTO cases(q,target) VALUES (?,?)",
                        [(q, ids[i]) for q, i in data["cases"]],
                    )

    @staticmethod
    def demo_data():
        return json.loads(Path(__file__).with_name("demo.json").read_text(encoding="utf-8"))

    def metadata(self):
        with self.connection() as db:
            docs = [
                dict(row)
                for row in db.execute(
                    "SELECT id,name,length(body) AS chars,sample FROM docs ORDER BY id"
                )
            ]
            labels = self.labels(db)
        return {"documents": docs, "cases": labels}

    @staticmethod
    def labels(db):
        return [dict(row) for row in db.execute("SELECT id,q,target FROM cases ORDER BY id")]

    def read(self, doc_id):
        with self.connection() as db:
            row = db.execute("SELECT name,body FROM docs WHERE id=?", (doc_id,)).fetchone()
            return dict(row) if row else None

    def add(self, name, body):
        with self.connection(write=True) as db:
            count, chars = db.execute("SELECT COUNT(*),total(length(body)) FROM docs").fetchone()
            if count >= 100 or chars + len(body) > 1_000_000:
                raise CollectionError("Collection limit reached (100 documents or 1M characters).")
            if db.execute("SELECT 1 FROM docs WHERE name=? COLLATE NOCASE", (name,)).fetchone():
                raise CollectionError(
                    "That name already exists. Rename the file or remove the original."
                )
            doc_id = db.execute("INSERT INTO docs(name,body) VALUES (?,?)", (name, body)).lastrowid
            db.execute("UPDATE revisions SET docs=docs+1")
            return doc_id

    def remove(self, doc_id):
        with self.connection(write=True) as db:
            if not db.execute("DELETE FROM docs WHERE id=?", (doc_id,)).rowcount:
                return False
            db.execute("DELETE FROM cases WHERE target=?", (doc_id,))
            db.execute("UPDATE revisions SET docs=docs+1, labels=labels+1")
            return True

    def label(self, q, target):
        with self.connection(write=True) as db:
            if not db.execute("SELECT 1 FROM docs WHERE id=?", (target,)).fetchone():
                raise CollectionError("Choose an existing document.")
            if db.execute("SELECT count(*) FROM cases WHERE q<>?", (q,)).fetchone()[0] >= 100:
                raise CollectionError("Remove a question before adding more. Limit is 100.")
            db.execute(
                """INSERT INTO cases(q,target) VALUES (?,?)
                ON CONFLICT(q) DO UPDATE SET target=excluded.target""",
                (q, target),
            )
            db.execute("UPDATE revisions SET labels=labels+1")

    def unlabel(self, case_id):
        with self.connection(write=True) as db:
            if not db.execute("DELETE FROM cases WHERE id=?", (case_id,)).rowcount:
                return False
            db.execute("UPDATE revisions SET labels=labels+1")
            return True
