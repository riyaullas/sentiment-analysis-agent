"""Thin SQLite access layer (stdlib sqlite3 + pandas)."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator

import pandas as pd

from ..logging_utils import get_logger

log = get_logger(__name__)
SCHEMA = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    @contextmanager
    def connect(self, readonly: bool = False) -> Iterator[sqlite3.Connection]:
        if readonly:
            conn = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, check_same_thread=False)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, check_same_thread=False)
            conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            if not readonly:
                conn.commit()
        except Exception:
            if not readonly:
                conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        log.info("Schema ready at %s", self.path)

    def exists(self) -> bool:
        return self.path.exists() and self.path.stat().st_size > 0

    def query(self, sql: str, params: tuple | dict = ()) -> pd.DataFrame:
        with self.connect(readonly=True) as conn:
            return pd.read_sql_query(sql, conn, params=params)

    def upsert_frame(self, table: str, df: pd.DataFrame, key: str) -> int:
        cols = list(df.columns)
        placeholders = ",".join("?" for _ in cols)
        updates = ",".join(f"{c}=excluded.{c}" for c in cols if c != key)
        sql = (f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders}) "
               f"ON CONFLICT({key}) DO UPDATE SET {updates}")
        rows = [tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in r)
                for r in df.itertuples(index=False, name=None)]
        with self.connect() as conn:
            conn.executemany(sql, rows)
        return len(rows)

    def start_run(self, model_name: str, rule_version: str, target: str, config: dict) -> int:
        with self.connect() as conn:
            cur = conn.execute("INSERT INTO model_runs (model_name, rule_version, target, config_json) "
                               "VALUES (?,?,?,?)", (model_name, rule_version, target, json.dumps(config)))
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, n_items: int) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE model_runs SET finished_at=datetime('now'), n_items=? WHERE run_id=?",
                         (n_items, run_id))

    def insert_predictions(self, rows: Iterable[dict]) -> int:
        rows = list(rows)
        if not rows:
            return 0
        cols = ["run_id", "source", "item_id", "field", "category", "model_label", "p_negative", "p_neutral",
                "p_positive", "confidence", "dissatisfaction_score", "reasons"]
        with self.connect() as conn:
            conn.executemany(f"INSERT OR REPLACE INTO predictions ({','.join(cols)}) VALUES "
                             f"({','.join('?' for _ in cols)})", [tuple(r[c] for c in cols) for r in rows])
        return len(rows)
