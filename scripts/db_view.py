import sqlite3
from pathlib import Path

# DB file is located in the project root's scraper/data directory
DB_PATH = Path(__file__).resolve().parents[1] / "scraper" / "data" / "weee_debug.db"
print(f"Viewing database at: {DB_PATH}")
def dump_table(cursor, table):
    print(f"\n=== {table} ===")
    rows = cursor.execute(f"SELECT * FROM {table}").fetchall()
    if not rows:
        print("(no rows)")
        return
    col_names = [d[0] for d in cursor.description]
    print(" | ".join(col_names))
    for row in rows:
        print(" | ".join(str(value) for value in row))

with sqlite3.connect(DB_PATH) as conn:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    tables = [row[0] for row in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
    )]
    if not tables:
        print("No tables in database.")
    for tbl in tables:
        dump_table(cur, tbl)
