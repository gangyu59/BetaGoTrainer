# scripts/processor.py
import sqlite3
import json
import numpy as np

def flatten_board(board):
    """将 9x9 的二维 board 转为 3x81 的一维列表（独热编码）"""
    board = np.array(board)
    planes = np.zeros((3, board.shape[0], board.shape[1]), dtype=np.float32)

    for y in range(board.shape[0]):
        for x in range(board.shape[1]):
            val = board[y][x]
            if val == 1:
                planes[0][y][x] = 1  # 黑子
            elif val == 2:
                planes[1][y][x] = 1  # 白子
            else:
                planes[2][y][x] = 1  # 空位

    return planes.flatten().tolist()  # 返回 3*81 = 243 长度向量

def load_and_process_data(board_size=9):
    conn = sqlite3.connect("db/game_data.sqlite")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT board, policy FROM game_data
        WHERE board_size = ?
    """, (board_size,))
    rows = cursor.fetchall()
    conn.close()

    X, y = [], []
    for i, (board_json, policy_json) in enumerate(rows):
        if board_json is None or policy_json is None:
            print(f"⚠️ 第 {i+1} 条数据为空字段，跳过")
            continue

        try:
            board_raw = json.loads(board_json)  # 二维列表 9x9
            policy = json.loads(policy_json)    # 长度 81 向量

            if (
                isinstance(board_raw, list) and
                isinstance(policy, list) and
                len(policy) == board_size * board_size and
                len(board_raw) == board_size and
                all(len(row) == board_size for row in board_raw)
            ):
                board_vector = flatten_board(board_raw)
                X.append(board_vector)
                y.append(policy)
            else:
                print(f"⚠️ 第 {i+1} 条数据结构异常，跳过")

        except Exception as e:
            print(f"❌ 第 {i+1} 条样本解析失败: {e}")
            print(f"    原始 board: {board_json}")
            print(f"    原始 policy: {policy_json}")

    print(f"✅ 清洗后样本数: {len(X)}（board_size={board_size}）")
    return X, y
