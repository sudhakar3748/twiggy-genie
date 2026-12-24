"""SQLite for local development; PostgreSQL via psycopg for deployment."""
import os, sqlite3, json, contextlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "twiggy_genie_v1"
URL = os.getenv("DATABASE_URL", "")
PG = URL.startswith(("postgres://", "postgresql://"))
if not PG:
    path = URL.removeprefix("sqlite:///") if URL else str(ROOT / "twiggy.sqlite")
    if not Path(path).is_absolute(): path = str(ROOT / path)

class Connection:
    def __init__(self, raw): self.raw = raw
    def execute(self, sql, args=()):
        return self.raw.execute(sql.replace("?", "%s") if PG else sql, args)
    def one(self, sql, args=()): return self.execute(sql, args).fetchone()
    def all(self, sql, args=()): return self.execute(sql, args).fetchall()

@contextlib.contextmanager
def tx(write=False):
    if PG:
        import psycopg
        from psycopg.rows import dict_row
        raw = psycopg.connect(URL, row_factory=dict_row)
    else:
        raw = sqlite3.connect(path, timeout=20)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys=ON")
        raw.execute("PRAGMA busy_timeout=20000")
        raw.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield Connection(raw)
        raw.commit()
    except BaseException:
        raw.rollback()
        raise
    finally:
        raw.close()

def j(x): return json.dumps(x, ensure_ascii=False, separators=(",",":"))
def read(x): return json.loads(x)
def lock_user(db, uid):
    row = db.one("SELECT * FROM users WHERE id=?" + (" FOR UPDATE" if PG else ""), (uid,))
    return row
def init():
    tables = [
        "CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,profile TEXT NOT NULL,created DOUBLE PRECISION NOT NULL)",
        "CREATE TABLE IF NOT EXISTS restaurants(id TEXT PRIMARY KEY,city TEXT NOT NULL,payload TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS dishes(id TEXT PRIMARY KEY,restaurant_id TEXT NOT NULL REFERENCES restaurants(id),payload TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS restaurants_city ON restaurants(city)",
        "CREATE INDEX IF NOT EXISTS dishes_restaurant ON dishes(restaurant_id)",
        "CREATE TABLE IF NOT EXISTS carts(user_id TEXT PRIMARY KEY REFERENCES users(id),version INTEGER NOT NULL,items TEXT NOT NULL,constraints_json TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),cart_version INTEGER NOT NULL,snapshot TEXT NOT NULL,expires DOUBLE PRECISION NOT NULL,stage INTEGER NOT NULL,consumed INTEGER NOT NULL)",
        "CREATE INDEX IF NOT EXISTS confirmations_owner ON confirmations(user_id)",
        "CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),created DOUBLE PRECISION NOT NULL,snapshot TEXT NOT NULL,cancelled DOUBLE PRECISION)",
        "CREATE INDEX IF NOT EXISTS orders_owner ON orders(user_id)",
        "CREATE TABLE IF NOT EXISTS conversations(user_id TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL)",
    ]
    with tx(True) as db:
        for sql in tables: db.execute(sql)
        for x in read((DATA/"restaurants.json").read_text()):
            db.execute("INSERT INTO restaurants(id,city,payload) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING",(x["id"],x["city"],j(x)))
        for x in read((DATA/"dishes.json").read_text()):
            db.execute("INSERT INTO dishes(id,restaurant_id,payload) VALUES(?,?,?) ON CONFLICT(id) DO NOTHING",(x["id"],x["restaurant_id"],j(x)))
