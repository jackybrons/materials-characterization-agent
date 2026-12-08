"""Transactional object records beside the legacy studies table."""
import json
import sqlite3


class Repository:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='xps_objects'").fetchone():
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='studies'").fetchone():
                    backup = path.with_suffix('.pre-rounds.sqlite3')
                    if not backup.exists():
                        with sqlite3.connect(backup) as target:
                            db.backup(target)
                db.execute('CREATE TABLE xps_objects (kind TEXT, id TEXT, study_id TEXT, payload TEXT NOT NULL, PRIMARY KEY(kind,id))')

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute('PRAGMA busy_timeout=30000')
        return db

    def put(self, kind, identifier, study_id, value):
        with self.connect() as db:
            db.execute('INSERT INTO xps_objects VALUES (?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET payload=excluded.payload',
                       (kind, identifier, study_id, json.dumps(value, ensure_ascii=False, allow_nan=False)))

    def get(self, kind, identifier):
        with self.connect() as db:
            row = db.execute('SELECT payload FROM xps_objects WHERE kind=? AND id=?', (kind, identifier)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, kind, study_id=None):
        with self.connect() as db:
            rows = db.execute('SELECT payload FROM xps_objects WHERE kind=?' + (' AND study_id=?' if study_id else ''),
                              (kind, study_id) if study_id else (kind,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def append_run(self, study_id, run):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            study = json.loads(db.execute('SELECT payload FROM studies WHERE id=?', (study_id,)).fetchone()[0])
            study['runs'].append(run)
            db.execute('UPDATE studies SET payload=? WHERE id=?', (json.dumps(study, ensure_ascii=False, allow_nan=False), study_id))
