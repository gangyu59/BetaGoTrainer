# scripts/selfplay_runner.py
import subprocess
import os

def run_self_play(rounds=1, board_size=9):
    print(f"📥 调用模拟自博弈脚本，棋盘尺寸: {board_size}")

    try:
        result = subprocess.run(
            ["node", "scripts/node/playwright_selfplay.js", str(rounds), str(board_size)],
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=60,
            check=True
        )
        print("✅ 模拟自博弈执行完成")
        print(result.stdout)
        return True
    except subprocess.TimeoutExpired:
        print("⏰ 模拟自博弈超时")
        return False
    except subprocess.CalledProcessError as e:
        print("🔥 模拟自博弈失败:", e.stderr)
        return False
    except Exception as e:
        print("🔥 运行错误:", str(e))
        return False
