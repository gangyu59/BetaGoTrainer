# scripts/downloader.py
import os, sqlite3, json

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "db", "game_data.sqlite")

def ensure_db():
    """确保数据库和 game_data 表存在（若无则创建）。"""
    os.makedirs(os.path.join(BASE_DIR, "db"), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # 统一的训练数据表（含 board_size 字段，便于过滤）
    cur.execute("""
    CREATE TABLE IF NOT EXISTS game_data (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id TEXT,
        step INTEGER,
        board TEXT,      -- JSON
        policy TEXT,     -- JSON，可为空
        action TEXT,     -- JSON
        player INTEGER,
        winner INTEGER,
        board_size INTEGER
    );
    """)
    conn.commit()
    conn.close()
    return DB_PATH

def _table_exists(cur, name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?;", (name,))
    return cur.fetchone() is not None

def _column_exists(cur, table: str, col: str) -> bool:
    cur.execute(f"PRAGMA table_info({table})")
    return any(row[1] == col for row in cur.fetchall())

def fetch_data_from_db(board_size: int | None = None, limit: int = 50000):
    """
    从 SQLite 读取 (board, action) 并解析为 Python 对象。
    兼容两种表名：优先使用 game_data；如不存在则使用 game_records。
    若存在 board_size 列且传入了 board_size，则按其过滤。
    """
    ensure_db()  # 确保库与表存在
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    table = None
    if _table_exists(cur, "game_data"):
        table = "game_data"
    elif _table_exists(cur, "game_records"):
        table = "game_records"
    else:
        conn.close()
        raise RuntimeError("数据库中既没有 'game_data' 也没有 'game_records' 表。")

    has_board_size = _column_exists(cur, table, "board_size")

    if board_size is not None and has_board_size:
        cur.execute(
            f"SELECT board, action FROM {table} WHERE board_size=? "
            "ORDER BY game_id, step LIMIT ?;",
            (board_size, limit)
        )
    else:
        cur.execute(
            f"SELECT board, action FROM {table} "
            "ORDER BY game_id, step LIMIT ?;",
            (limit,)
        )

    rows = cur.fetchall()
    conn.close()

    data = []
    for b, a in rows:
        try:
            state = json.loads(b) if isinstance(b, str) else b
            action = json.loads(a) if isinstance(a, str) else a
            data.append((state, action))
        except Exception:
            # 跳过无法解析的脏数据
            continue
    return data
