# scripts/api.py
import datetime
import json
import os
import sqlite3
import traceback
import subprocess
import uuid

import torch
from fastapi import FastAPI, APIRouter, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from scripts import self_play_runner
from scripts.processor import load_and_process_data
from scripts.trainer import train_model, load_latest_model
from scripts.export import export_weights
from scripts.self_play_runner import run_self_play
from scripts.evaluate import evaluate_model
from scripts.utils import to_json_safe
from scripts.ml.train_pipeline import run_training
# from scripts.ml.train_pipeline_az import run_training_az



# ✅ 初始化 router
router = APIRouter()


# ✅ 获取当前文件的项目根目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # scripts/
ROOT_DIR = os.path.abspath(os.path.join(BASE_DIR, ".."))  # BetaGoTrainer/

# ✅ 拼接静态资源绝对路径
TRAINERUI_DIR = os.path.join(ROOT_DIR, "TrainerUI")
BETAGO_DIR = os.path.join(ROOT_DIR, "BetaGo")

# 数据库路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "db", "game_data.sqlite")
print("📂 当前 BetaGo DB 路径:", DB_PATH)

# 全局训练状态
# 顶部一起加
import asyncio
import datetime
import traceback
from concurrent.futures import ThreadPoolExecutor

# 全局训练状态
status = {
    "status": "idle",
    "epoch": 0,
    "total": 0,
    "metrics": {},
    "logs": [],
    "last_updated": None,
    "progress": 0
}

stop_requested = False  # ✅ 中止训练的标志

def append_log(msg: str):
    print(msg)
    status["logs"].append(msg)
    status["last_updated"] = datetime.datetime.now().isoformat()

# 单线程后台执行器（避免并发训练）
_executor = ThreadPoolExecutor(max_workers=1)


# ==== Replay Buffer: 最近 K 轮数据混合 ====
from collections import deque
import numpy as np

REPLAY_MAX_ROUNDS = 5       # 记忆最近 K 轮
REPLAY_MIX_RATIO  = 0.5     # 本轮数据 : 回放数据 = 1 : ratio
_replay_buffer = deque(maxlen=REPLAY_MAX_ROUNDS)

def _add_to_replay(X, y):
    """把本轮样本塞到回放池（只存 numpy 数组/列表即可）。"""
    try:
        X_np = np.asarray(X)
        y_np = np.asarray(y)
    except Exception:
        # 兜底：如果不是 numpy，直接存原对象
        X_np, y_np = X, y
    _replay_buffer.append((X_np, y_np))

def _mix_with_replay(X, y, ratio=REPLAY_MIX_RATIO, log=print):
    """将当前 (X,y) 与回放样本按比例混合后返回。"""
    if not _replay_buffer or ratio <= 0:
        return X, y

    # 汇总回放池
    X_hist = np.concatenate([np.asarray(a[0]) for a in _replay_buffer], axis=0)
    y_hist = np.concatenate([np.asarray(a[1]) for a in _replay_buffer], axis=0)

    n_cur = len(X)
    n_add = max(1, int(n_cur * ratio))
    idx = np.random.choice(len(X_hist), size=min(n_add, len(X_hist)), replace=False)

    X_mix = np.concatenate([np.asarray(X), X_hist[idx]], axis=0)
    y_mix = np.concatenate([np.asarray(y), y_hist[idx]], axis=0)

    # 打乱
    p = np.random.permutation(len(X_mix))
    X_mix, y_mix = X_mix[p], y_mix[p]

    log(f"🧰 Replay 混合：当前 {len(X)} 条 + 回放 {len(idx)} 条 → 训练 {len(X_mix)} 条")
    return X_mix, y_mix



# @router.post("/api/train")
# async def train(request: Request):
#     global stop_requested, status
#
#     if status.get("status") == "training":
#         return JSONResponse(status_code=409, content={"status": "busy", "message": "已有训练在进行中"})
#
#     cfg = await request.json()
#     board_size = int(cfg.get("board_size", 9))
#     epochs     = int(cfg.get("epochs", 20))
#     cycles     = int(cfg.get("batchSize", 5))
#     games_per_cycle = int(cfg.get("gamesPerCycle", 10))
#
#     stop_requested = False
#     status.update({
#         "status": "training",
#         "epoch": 0,
#         "total": cycles * epochs,
#         "progress": 0,
#         "logs": [],
#         "last_updated": datetime.datetime.now().isoformat(),
#         "metrics": {
#             "loss_curve": [],
#             "accuracy_curve": [],
#             "entropy_curve": [],
#             "cycle_loss_trend": [],
#             "cycle_accuracy_trend": [],
#             "cycle_entropy_trend": [],
#             "arena_winrate": None,
#             "cycle_winrate_trend": [],   # ✅ 胜率趋势
#             "elo_curve": []              # ✅ Elo 曲线
#         }
#     })
#
#     loop = asyncio.get_event_loop()
#
#     def _is_stopped():
#         return stop_requested
#
#     # ✅ 改为调用 AZ 训练流水线（含 Arena 胜率、Elo、自动晋升）
#     loop.run_in_executor(
#         _executor,
#         run_training,                 # ← 注意这里
#         board_size, epochs, cycles,
#         status, append_log, _is_stopped,
#         games_per_cycle,                 # games_per_cycle
#         320,                             # playouts 起点（会在 pipeline 内渐进式调高）
#         6,                               # temp_moves 起点
#         "cpu"
#     )
#
#     return {"status": "started"}


# ===== /api/train 处理器：请用这整段替换你现在的 =====
@router.post("/api/train")
async def train(request: Request):
    """启动训练，但立即返回；训练在后台线程里跑。前端靠 /api/status 轮询进度/曲线。"""
    global stop_requested, status

    # 正在训练就不再启动
    if status.get("status") == "training":
        return JSONResponse(status_code=409, content={"status": "busy", "message": "已有训练在进行中"})

    cfg = await request.json()
    board_size = int(cfg.get("board_size", 9))
    epochs     = int(cfg.get("epochs", 20))
    batch_size = int(cfg.get("batchSize", 5))

    # 初始化全局状态（保持老的三条曲线 + 三个跨轮柱）
    stop_requested = False
    status.update({
        "status": "training",
        "epoch": 0,
        "total": batch_size * epochs,
        "progress": 0,
        "logs": [],
        "last_updated": datetime.datetime.now().isoformat(),
        "metrics": {
            "loss_curve": [],
            "accuracy_curve": [],
            "entropy_curve": [],
            "action_distribution": {},
            "cycle_loss_trend": [],
            "cycle_accuracy_trend": [],
            "cycle_entropy_trend": []
        }
    })

    # 提供一个查询停止状态的闭包
    def _is_stopped():
        return stop_requested

    # 只传 6 个参数 —— 和 run_training 定义完全一致
    loop = asyncio.get_event_loop()
    loop.run_in_executor(
        _executor,
        run_training,
        board_size, epochs, batch_size,
        status, append_log, _is_stopped
    )

    return {"status": "started"}


# @router.get("/api/status")
# def get_status():
#     # 确保 metrics 字段齐全（不会出现 KeyError）
#     m = status.setdefault("metrics", {})
#     m.setdefault("loss_curve", [])
#     m.setdefault("accuracy_curve", [])
#     m.setdefault("entropy_curve", [])
#     m.setdefault("action_distribution", {})
#     m.setdefault("cycle_loss_trend", [])
#     m.setdefault("cycle_accuracy_trend", [])
#     m.setdefault("cycle_entropy_trend", [])
#     m.setdefault("cycle_winrate_trend", [])   # 跨轮胜率（0~1）
#     m.setdefault("arena_winrate", None)       # 最近一次 Arena 胜率（0~1 或 None）
#     m.setdefault("elo_trend", [])             # Elo 折线（每轮一个点）
#     m.setdefault("elo_current", 1000.0)       # 当前 Elo
#     m.setdefault("elo_best", 1000.0)          # best 模型 Elo（做期望值基准）
#
#     payload = {
#         "status": status.get("status"),
#         "epoch": int(status.get("epoch", 0)),
#         "total": int(status.get("total", 0)),
#         "progress": status.get("progress", 0),
#         "metrics": {
#             "loss_curve": list(m.get("loss_curve", [])),
#             "accuracy_curve": list(m.get("accuracy_curve", [])),
#             "entropy_curve": list(m.get("entropy_curve", [])),
#             "action_distribution": m.get("action_distribution", {}),
#             "cycle_loss_trend": list(m.get("cycle_loss_trend", [])),
#             "cycle_accuracy_trend": list(m.get("cycle_accuracy_trend", [])),
#             "cycle_entropy_trend": list(m.get("cycle_entropy_trend", [])),
#             "cycle_winrate_trend": list(m.get("cycle_winrate_trend", [])),
#             "arena_winrate": m.get("arena_winrate", None),
#             "elo_trend": list(m.get("elo_trend", [])),
#             "elo_current": float(m.get("elo_current", 1000.0)),
#             "elo_best": float(m.get("elo_best", 1000.0)),
#         },
#         "last_updated": status.get("last_updated"),
#         "server_time": datetime.datetime.now().isoformat(),
#         "logs": list(status.get("logs", [])),
#         "error": status.get("error", None),
#     }
#
#     return JSONResponse(
#         content=to_json_safe(payload),
#         headers={"Access-Control-Allow-Origin": "*"}
#     )

@router.get("/api/status")
def get_status():
    metrics_data = status.setdefault("metrics", {
        "loss_curve": [],
        "accuracy_curve": [],
        "entropy_curve": [],
        "action_distribution": {},
        "cycle_loss_trend": [],
        "cycle_accuracy_trend": [],
        "cycle_entropy_trend": []
    })

    current_status = {
        "status": status.get("status"),
        "epoch": int(status.get("epoch", 0)),
        "total": int(status.get("total", 0)),
        "progress": status.get("progress", 0),
        "metrics": {
            "loss_curve": list(metrics_data.get("loss_curve", [])),
            "accuracy_curve": list(metrics_data.get("accuracy_curve", [])),
            "entropy_curve": list(metrics_data.get("entropy_curve", [])),
            "action_distribution": metrics_data.get("action_distribution", {}),
            "cycle_loss_trend": list(metrics_data.get("cycle_loss_trend", [])),
            "cycle_accuracy_trend": list(metrics_data.get("cycle_accuracy_trend", [])),
            "cycle_entropy_trend": list(metrics_data.get("cycle_entropy_trend", []))
        },
        "last_updated": status.get("last_updated"),
        "server_time": datetime.datetime.now().isoformat(),
        "logs": list(status.get("logs", [])),
        "error": status.get("error", None)
    }

    return JSONResponse(
        content=to_json_safe(current_status),
        headers={"Access-Control-Allow-Origin": "*"}
    )


@router.post("/api/stop")
async def stop():
    global stop_requested
    stop_requested = True
    status["status"] = "idle"
    append_log("🛑 收到停止训练请求，将尽快终止流程")
    return {"status": "stopped"}



@router.get("/api/count")
def get_record_count():
    if not os.path.exists(DB_PATH):
        return {"count": 0}
    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM game_records")
        count = cur.fetchone()[0]
        conn.close()
        return {"count": count}
    except Exception as e:
        return {"error": str(e)}


@router.get("/api/selfplay")
async def selfplay(size: int = 9):
    try:
        print(f"📥 调用 Node.js 自博弈模拟，棋盘尺寸: {size}")
        result = subprocess.run(
            ["node", "scripts/node/playwright_selfplay.js", str(size)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30  # 秒
        )

        print("📤 Node stdout:")
        print(result.stdout)
        print("⚠️ Node stderr:")
        print(result.stderr)

        if result.returncode != 0:
            return {"success": False, "error": "自博弈脚本运行失败", "stderr": result.stderr}

        return {"success": True, "stdout": result.stdout}

    except subprocess.TimeoutExpired:
        return {"success": False, "error": "自博弈超时"}
    except Exception as e:
        return {"success": False, "error": str(e)}





@router.get("/api/evaluate")
def trigger_evaluation():
    try:
        append_log("🧪 开始评估模型...")
        result = evaluate_model(board_size=9)
        append_log(f"✅ 评估完成: {result}")
        return {"result": result}
    except Exception as e:
        append_log(f"❌ 评估失败: {str(e)}")
        return {"error": str(e)}


@router.post("/api/save_game")
async def save_game(request: Request):
    try:
        data = await request.json()
        board_size = int(data.get("board_size", 9))
        moves = data.get("moves", [])
        winner = data.get("winner", "unknown")
        print(f"📥 收到对局保存请求，共 {len(moves)} 步（胜者: {winner}）")

        if not moves:
            return JSONResponse(status_code=400, content={"error": "No moves provided"})

        game_id = str(uuid.uuid4())
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()

        c.execute("""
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

        valid_steps = 0

        for i, move in enumerate(moves):
            # print(f"\n🔍 第 {i} 步原始数据: {move}")
            board = move.get("board")
            policy = move.get("policy")
            action = move.get("action")
            player = move.get("player")

            # print(f"  ├─ board: {move.get('board')}")
            # print(f"  ├─ policy: {move.get('policy')}")
            # print(f"  ├─ action: {move.get('action')}")
            # print(f"  └─ player: {move.get('player')}")


            # ✅ 校验字段合法性
            if (
                board is None or not isinstance(board, list) or
                len(board) != board_size or
                any(len(row) != board_size for row in board) or
                action is None or player is None
            ):
                print(f"⚠️ 第 {i} 步数据不合法，跳过")
                continue

            try:
                c.execute("""
                INSERT INTO game_data (game_id, step, board, policy, action, player, winner, board_size)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    game_id,
                    i,
                    json.dumps(board),
                    json.dumps(policy) if policy else None,
                    json.dumps(action),
                    player,
                    winner,
                    board_size
                ))
                valid_steps += 1
            except Exception as e:
                print(f"❌ 第 {i} 步插入失败:", e)

        conn.commit()
        conn.close()

        print(f"✅ 成功保存 {valid_steps} 步")
        return {"status": "ok", "steps": valid_steps}

    except Exception as e:
        traceback.print_exc()
        return JSONResponse(status_code=500, content={"error": str(e)})



# @router.post("/api/train_az")
# async def train_az(request: Request):
#     global stop_requested, status
#
#     if status.get("status") == "training":
#         return JSONResponse(status_code=409, content={"status":"busy","message":"已有训练在进行中"})
#
#     cfg = await request.json()
#     board_size = int(cfg.get("board_size", 9))
#     epochs = int(cfg.get("epochs", 5))
#     cycles = int(cfg.get("batch_size", 5))
#     games_per_cycle = int(cfg.get("games_per_cycle", 10))
#     playouts = int(cfg.get("playouts", 320))
#     temp_moves = int(cfg.get("temp_moves", 6))
#
#     stop_requested = False
#     status.update({
#         "status": "training",
#         "epoch": 0, "total": epochs, "progress": 0,
#         "logs": [], "last_updated": datetime.datetime.now().isoformat(),
#         "metrics": {
#             "loss_curve": [], "accuracy_curve": [], "entropy_curve": [],
#             "cycle_loss_trend": [], "cycle_accuracy_trend": [], "cycle_entropy_trend": [],
#             "action_distribution": {}
#         }
#     })
#
#     loop = asyncio.get_event_loop()
#     def _is_stopped(): return stop_requested
#
#     loop.run_in_executor(
#         _executor,
#         run_training_az,
#         board_size, epochs, cycles, status, append_log, _is_stopped,
#         games_per_cycle, playouts, temp_moves, "cpu"
#     )
#
#     return {"status": "started"}



# ✅ 注册接口路由
app = FastAPI()
app.include_router(router)

# ✅ 显式挂载静态目录（注意路径正确）
app.mount("/trainerui", StaticFiles(directory=TRAINERUI_DIR, html=True), name="trainerui")
app.mount("/betago", StaticFiles(directory=BETAGO_DIR, html=True), name="betago")
app.mount("/assets", StaticFiles(directory=os.path.join(BETAGO_DIR, "assets")), name="assets")
app.mount("/static", StaticFiles(directory=os.path.join(TRAINERUI_DIR, "static")), name="static")
app.mount("/css", StaticFiles(directory=os.path.join(TRAINERUI_DIR, "css")), name="css")


# from fastapi.routing import APIRoute
#
# print("✅ FastAPI 注册路由如下:")
# for route in app.routes:
#     if isinstance(route, APIRoute):
#         print(f"➡️  {route.path} ({','.join(route.methods)})")
#     else:
#         print(f"📁 静态挂载: {route.path} ({type(route).__name__})")
