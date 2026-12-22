"""`snapshot`: pull the shop's tables from Redshift into a local SQLite file.

The file is built next to the old one and swapped in only when every table succeeded, so a failed run
leaves the previous snapshot untouched and a finished run never mixes old and new rows of a table.
The snapshot file holds nothing but the snapshot: later pieces keep their own state (ledger, run log)
in other files, because this file is replaced on every run.
"""
import os
import shutil
import sqlite3
import time
from datetime import datetime, timezone

from core.db import Redshift, RedshiftError
from core.queries import BY_NAME, QUERIES, Query
from core.shop import Shop

META = "_snapshot_meta"


def list_tables():
    for q in QUERIES:
        print(f"{q.group:13} {q.name}")
    return 0


def _convert(value, kind):
    if value is None or kind is None:
        return value
    try:
        return int(value) if kind == "int" else float(value)
    except ValueError:
        return value


def _date_range(con, q: Query):
    if not q.date_col:
        return None, None
    col = q.date_col
    if q.date_kind == "epoch_s":
        # some sources mix seconds and milliseconds in one column
        secs = f"CASE WHEN {col} > 100000000000 THEN {col} / 1000 ELSE {col} END"
        sql = (f"SELECT datetime(min({secs}), 'unixepoch'), datetime(max({secs}), 'unixepoch') "
               f"FROM {q.name} WHERE {col} > 0")
    else:
        sql = f"SELECT min({col}), max({col}) FROM {q.name} WHERE {col} IS NOT NULL AND {col} <> ''"
    return con.execute(sql).fetchone()


def _pull(db: Redshift, con, q: Query, page_size: int):
    """Pull one table. Returns (rows stored, rows Redshift counted just before)."""
    source_rows, distinct_keys = db.count(q.sql, q.key)
    if source_rows != distinct_keys:
        raise RedshiftError(f"{q.name}: key {q.key} is not unique ({source_rows} rows, {distinct_keys} keys)")
    ints, reals = set(q.ints.split()), set(q.reals.split())
    con.execute(f"DROP TABLE IF EXISTS {q.name}")
    stored, created = 0, False
    for page in db.pages(q.sql, q.key, page_size):
        if not created:
            cols = ", ".join(
                f"{c} {'INTEGER' if c in ints else 'REAL' if c in reals else 'TEXT'}"
                + (" PRIMARY KEY" if c == q.key else "") for c in page.columns)
            con.execute(f"CREATE TABLE {q.name} ({cols})")
            kinds = ["int" if c in ints else "real" if c in reals else None for c in page.columns]
            insert = f"INSERT INTO {q.name} VALUES ({', '.join('?' * len(page.columns))})"
            created = True
        con.executemany(insert, ([_convert(v, k) for v, k in zip(row, kinds)] for row in page.rows))
        stored += len(page.rows)
    return stored, source_rows


def _pull_checked(db: Redshift, con, q: Query):
    """rsq.sh reads one result page only. If a page came back cut short, fewer rows arrive than Redshift
    counted; then pull again with smaller pages."""
    page_size = q.page_size
    for _ in range(4):
        stored, source_rows = _pull(db, con, q, page_size)
        if stored >= source_rows:
            return stored, source_rows
        print(f"  {q.name}: got {stored} of {source_rows} rows, retrying with smaller pages", flush=True)
        page_size = max(page_size // 4, 500)
    raise RedshiftError(f"{q.name}: still short after retries ({stored} of {source_rows} rows)")


def run(shop: Shop, only=None, resume=False, db: Redshift | None = None):
    queries = QUERIES
    if only:
        unknown = [n for n in only if n not in BY_NAME]
        if unknown:
            raise SystemExit(f"Unknown table(s): {', '.join(unknown)}. See: python -m runtime snapshot --list")
        queries = [BY_NAME[n] for n in only]
    db = db or Redshift(shop)
    final = shop.snapshot_path
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_suffix(".sqlite.tmp")
    if tmp.exists() and not resume:
        tmp.unlink()
    if only and final.exists() and not tmp.exists():
        shutil.copyfile(final, tmp)

    con = sqlite3.connect(tmp)
    con.execute(f"""CREATE TABLE IF NOT EXISTS {META} (
        table_name TEXT PRIMARY KEY, table_group TEXT, row_count INTEGER, source_row_count INTEGER,
        date_column TEXT, date_min TEXT, date_max TEXT, pulled_at_utc TEXT, seconds REAL,
        company_id INTEGER, note TEXT)""")
    if resume:
        done = {r[0] for r in con.execute(f"SELECT table_name FROM {META}")}
        queries = [q for q in queries if q.name not in done]
    print(f"Snapshot for {shop.name} (company {shop.company_id}), {len(queries)} tables")
    print(f"{'table':30} {'rows':>8}  {'date range':43} seconds")
    try:
        for q in queries:
            started = time.time()
            stored, source_rows = _pull_checked(db, con, q)
            date_min, date_max = _date_range(con, q)
            pulled_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            seconds = round(time.time() - started, 1)
            con.execute(f"INSERT OR REPLACE INTO {META} VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (q.name, q.group, stored, source_rows, q.date_col, date_min, date_max, pulled_at,
                         seconds, shop.company_id, q.note))
            con.commit()
            span = f"{(date_min or '-')[:19]} to {(date_max or '-')[:19]}"
            print(f"{q.name:30} {stored:>8}  {span:43} {seconds}", flush=True)
    except BaseException:
        con.rollback()
        con.close()
        print("Snapshot failed; the previous snapshot file is unchanged. "
              "The tables pulled so far are kept: run again with --resume to pull only the rest.")
        raise
    con.close()
    os.replace(tmp, final)
    os.chmod(final, 0o600)
    print(f"Done: {final}")
    return 0
