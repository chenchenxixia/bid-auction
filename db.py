# -*- coding: utf-8 -*-
"""数据库层：SQLite 初始化 + 常用辅助。"""
import os
import sqlite3
import datetime
import secrets
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("BID_AUCTION_DATA_DIR", os.path.join(BASE_DIR, "data"))
DB_PATH = os.environ.get("BID_AUCTION_DB_PATH", os.path.join(DATA_DIR, "bid_auction.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'sub',          -- super=总管理员 / sub=子管理员
    display_name TEXT,
    status TEXT NOT NULL DEFAULT 'active',      -- active / disabled
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS sales_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT UNIQUE,                        -- 编号 JP+年月日+6位流水
    title TEXT NOT NULL,
    material_name TEXT NOT NULL,
    spec TEXT,
    quantity TEXT,
    unit TEXT,
    order_date TEXT,
    remark TEXT,
    bid_start_time TEXT,
    bid_end_time TEXT,
    mode TEXT NOT NULL DEFAULT 'one_price',     -- one_price=一口价 / auction=竞拍加价
    start_price REAL,                            -- 竞拍起拍价（一口价为空）
    status TEXT NOT NULL DEFAULT 'active',      -- active / disabled / deleted / finished
    winner_bid_id INTEGER,
    created_by TEXT,
    created_by_id INTEGER,                      -- 创建者 users.id（子管理员/总管理员）
    authorized_ids TEXT,                        -- 授权可查看的子管理员 users.id（逗号分隔）
    created_at TEXT,
    deleted_at TEXT
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    cust_name TEXT NOT NULL,
    client_id INTEGER,                          -- 来源客户主数据 clients.id（可为空=手工输入）
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    password_plain TEXT,                        -- 临时明文密码（供管理员线下分发）
    status TEXT NOT NULL DEFAULT 'active',      -- active / expired / disabled
    disabled_by_order INTEGER NOT NULL DEFAULT 0, -- 1=因整单停用而禁用，整单启用时恢复
    created_at TEXT,
    FOREIGN KEY(order_id) REFERENCES sales_orders(id)
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_no TEXT UNIQUE NOT NULL,             -- 客户编号
    client_name TEXT NOT NULL,                  -- 客户名称
    remark TEXT,
    status TEXT NOT NULL DEFAULT 'active',      -- active / disabled
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS bids (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    price REAL NOT NULL,
    remark TEXT,
    created_at TEXT,
    updated_at TEXT,
    submit_count INTEGER DEFAULT 1,
    UNIQUE(order_id, customer_id),
    FOREIGN KEY(order_id) REFERENCES sales_orders(id),
    FOREIGN KEY(customer_id) REFERENCES customers(id)
);
CREATE TABLE IF NOT EXISTS bid_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    customer_id INTEGER NOT NULL,
    price REAL NOT NULL,
    delta REAL,                                 -- 竞拍加价幅度；一口价为空
    remark TEXT,
    created_at TEXT,
    FOREIGN KEY(order_id) REFERENCES sales_orders(id),
    FOREIGN KEY(customer_id) REFERENCES customers(id)
);
CREATE TABLE IF NOT EXISTS operation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT,
    ip TEXT,
    operator_type TEXT,      -- admin / customer
    operator_role TEXT,      -- super / sub / NULL(客户)
    operator_name TEXT,
    operator_id INTEGER,     -- users.id / customers.id（本人识别）
    action TEXT,
    target TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE INDEX IF NOT EXISTS idx_customers_order ON customers(order_id);
CREATE INDEX IF NOT EXISTS idx_bids_order ON bids(order_id);
CREATE INDEX IF NOT EXISTS idx_bid_events_order ON bid_events(order_id);
CREATE INDEX IF NOT EXISTS idx_logs_ts ON operation_logs(ts);
"""


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn():
    data_dir = os.path.dirname(DB_PATH)
    if data_dir:
        os.makedirs(data_dir, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _migrate(conn):
    """为既有库补充新增列（编号/创建者/授权/日志操作人），并回填老数据编号。"""
    def cols(table):
        return [r["name"] for r in conn.execute("PRAGMA table_info(%s)" % table)]
    sc = cols("sales_orders")
    if "order_no" not in sc:
        conn.execute("ALTER TABLE sales_orders ADD COLUMN order_no TEXT")
    if "mode" not in sc:
        conn.execute("ALTER TABLE sales_orders ADD COLUMN mode TEXT DEFAULT 'one_price'")
    if "start_price" not in sc:
        conn.execute("ALTER TABLE sales_orders ADD COLUMN start_price REAL")
    if "created_by_id" not in sc:
        conn.execute("ALTER TABLE sales_orders ADD COLUMN created_by_id INTEGER")
    if "authorized_ids" not in sc:
        conn.execute("ALTER TABLE sales_orders ADD COLUMN authorized_ids TEXT")
    if "operator_id" not in cols("operation_logs"):
        conn.execute("ALTER TABLE operation_logs ADD COLUMN operator_id INTEGER")
    cc = cols("customers")
    if "client_id" not in cc:
        conn.execute("ALTER TABLE customers ADD COLUMN client_id INTEGER")
    if "disabled_by_order" not in cc:
        conn.execute("ALTER TABLE customers ADD COLUMN disabled_by_order INTEGER NOT NULL DEFAULT 0")
    # 回填老数据编号（JP+日期+6位流水，删除不复用）
    rows = conn.execute(
        "SELECT id, order_date FROM sales_orders WHERE order_no IS NULL OR order_no='' ORDER BY id"
    ).fetchall()
    if rows:
        counters = {}
        for r in rows:
            d = (r["order_date"] or "")[:10].replace("-", "")
            if not d:
                d = datetime.date.today().strftime("%Y%m%d")
            counters[d] = counters.get(d, 0) + 1
            conn.execute("UPDATE sales_orders SET order_no=? WHERE id=?",
                         ("JP" + d + str(counters[d]).zfill(6), r["id"]))
    conn.commit()


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    _migrate(conn)
    # 初始化客户编号高水位（删除客户后编号仍不复用）
    maxseq = 0
    for r in conn.execute("SELECT client_no FROM clients WHERE client_no LIKE 'KH%'"):
        v = str(r["client_no"])[2:]
        if v.isdigit():
            maxseq = max(maxseq, int(v))
    row = conn.execute("SELECT value FROM app_meta WHERE key='client_seq'").fetchone()
    if not row:
        conn.execute("INSERT INTO app_meta(key, value) VALUES('client_seq', ?)", (str(maxseq),))
    elif int(row["value"] or 0) < maxseq:
        conn.execute("UPDATE app_meta SET value=? WHERE key='client_seq'", (str(maxseq),))
    cur = conn.execute("SELECT id FROM users WHERE username='admin'")
    if not cur.fetchone():
        # 优先使用 ADMIN_PASSWORD；未设置时生成随机初始密码并打印一次。
        pwd = os.environ.get("ADMIN_PASSWORD")
        generated = False
        if not pwd:
            pwd = secrets.token_urlsafe(9)
            generated = True
        conn.execute(
            "INSERT INTO users(username, password_hash, role, display_name, status, created_at) "
            "VALUES(?,?,?,?,?,?)",
            ("admin", generate_password_hash(pwd), "super", "总管理员", "active", now_str()),
        )
        if generated:
            print("=" * 56)
            print("  已创建总管理员账号：admin")
            print("  初始密码：%s" % pwd)
            print("  请登录后立即修改密码（或重启前设置 ADMIN_PASSWORD）。")
            print("=" * 56)
    conn.commit()
    conn.close()
