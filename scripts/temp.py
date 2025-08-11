# scripts/insert_dummy_data.py
import sqlite3
import json

DB_PATH = "db/game_data.sqlite"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# ✅ 确保表存在
cursor.execute("""
CREATE TABLE IF NOT EXISTS game_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id TEXT,
    step INTEGER,
    board TEXT,
    policy TEXT,
    action TEXT,
    player TEXT,
    winner TEXT,
    board_size INTEGER
)
""")

# ✅ 清空旧数据
cursor.execute("DELETE FROM game_data")

# ✅ 插入测试数据
board_size = 9
flat_board_len = board_size * board_size
game_id = "test_game"

for i in range(5):  # 插入5步模拟数据
    # ✅ board 格式为 2D 数组
    board = [[0 for _ in range(board_size)] for _ in range(board_size)]

    # ✅ policy 为一维数组（保留5位小数）
    policy = [round(1 / flat_board_len, 5)] * flat_board_len

    # ✅ action 为扁平坐标（例如 40）
    action = 40 + i

    player = "black" if i % 2 == 0 else "white"
    winner = "white_win"  # 示例用白胜

    cursor.execute("""
        INSERT INTO game_data (game_id, step, board, policy, action, player, winner, board_size)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        game_id,
        i,
        json.dumps(board),  # ✅ 存储二维数组
        json.dumps(policy),  # ✅ 存储一维均匀分布
        json.dumps(action),  # ✅ 存储数字形式也需 json.dumps
        player,
        winner,
        board_size
    ))

conn.commit()
conn.close()
print("✅ 已重新生成并插入测试数据（共 5 步）")
