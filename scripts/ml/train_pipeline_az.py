# scripts/ml/train_pipeline_az.py
import datetime
import os, json
import numpy as np
import torch
import torch.nn.functional as F
from collections import deque
from torch.utils.data import DataLoader, TensorDataset

from scripts.az.model import MiniAZ
from scripts.az.self_play import self_play_games
from scripts.az.mcts import MCTS  # 仅用于 Arena

# ===================== 导出给 BetaGo =====================
def export_policy_prior(prior, board, out_json="BetaGo/assets/model_weights.json"):
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    js = {str(board): {"policy": prior.tolist()}}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(js, f)
    return out_json

# ===================== 8 个群对称增强 =====================
def dihedral_augment(X, PI, board):
    """
    X: (N, 3, H, W)  PI: (N, H*W)
    返回增强后的 (N*8, 3, H, W) / (N*8, H*W)
    """
    H = W = board
    X = X.copy()
    PI = PI.copy().reshape(-1, H, W)

    X_aug, PI_aug = [], []
    for k in range(4):                # 旋转 0/90/180/270
        Xr  = np.rot90(X,  k, axes=(-2, -1))
        PIr = np.rot90(PI, k, axes=(-2, -1))
        X_aug.append(Xr);   PI_aug.append(PIr)

        Xf  = np.flip(Xr, axis=-1)    # 水平翻转
        PIf = np.flip(PIr, axis=-1)
        X_aug.append(Xf);   PI_aug.append(PIf)

    X_out = np.concatenate(X_aug, axis=0).astype(np.float32)
    PI_out = np.concatenate(PI_aug, axis=0).reshape(-1, H*W).astype(np.float32)
    return X_out, PI_out

# ===================== 轻量 Arena 门控 =====================
def _elo_update(ra: float, rb: float, wr: float, games: int, k: float = 32.0):
    """
    ra: 当前模型 Elo
    rb: best 模型 Elo
    wr: 当前模型对 best 的胜率 (0~1)
    games: 本次 Arena 的对局数
    K 采用每盘 32，汇总时 *games
    """
    # 期望得分（从 ra 视角）
    expected = 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))
    delta = k * games * (wr - expected)
    return ra + delta, rb - delta

def arena_winrate(net_a, net_b, board=9, games=20, playouts=96, device="cpu"):
    from scripts.az.self_play import Go9Env
    env = Go9Env(board)
    wins = 0
    for _ in range(games):
        s = np.zeros((board, board), dtype=np.int8)
        to_play = 1
        mcts_a = MCTS(env, net_a, board_size=board, c_puct=1.5, device=device)
        mcts_b = MCTS(env, net_b, board_size=board, c_puct=1.5, device=device)
        move_no = 0
        while True:
            tau = 1.0 if move_no < 4 else 1e-3
            if to_play == 1:
                _, a = mcts_a.run(s, to_play, playouts=playouts, temperature=tau)
            else:
                _, a = mcts_b.run(s, to_play, playouts=playouts, temperature=tau)
            s = env.next_state(s, a, to_play)
            to_play = 3 - to_play; move_no += 1
            if env.is_terminal(s):
                w = env.winner(s)
                if w == 1: wins += 1
                break
    return wins / max(1, games)

# ===================== 单轮训练（OneCycleLR） =====================
def train_epoch(
    net, opt, X, PI, Z, epochs, device="cpu",
    l2=1e-4, alpha_p=1.2, alpha_v=0.8  # 策略稍重，早期更稳
):
    ds = TensorDataset(
        torch.tensor(X,  dtype=torch.float32),
        torch.tensor(PI, dtype=torch.float32),
        torch.tensor(Z,  dtype=torch.float32),
    )
    loader = DataLoader(ds, batch_size=256, shuffle=True)
    total_steps = max(1, len(loader)) * epochs
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=5e-3, total_steps=total_steps,
        pct_start=0.3, div_factor=10, final_div_factor=100
    )

    loss_curve, acc_curve, ent_curve = [], [], []
    for _ in range(epochs):
        net.train()
        epoch_loss, seen = 0.0, 0
        for xb, pi_t, z_t in loader:
            xb = xb.to(device); pi_t = pi_t.to(device); z_t = z_t.to(device)
            p_logits, v = net(xb)
            loss_p = -(pi_t * torch.log_softmax(p_logits, dim=1)).sum(dim=1).mean()
            loss_v = F.mse_loss(v, z_t)
            l2_reg = sum((p**2).sum() for p in net.parameters())
            loss = alpha_p*loss_p + alpha_v*loss_v + l2*l2_reg

            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            opt.step(); scheduler.step()

            bs = xb.size(0); epoch_loss += float(loss.item()) * bs; seen += bs

        # 轻量评估（训练集切片）
        with torch.no_grad():
            net.eval()
            cut = min(512, len(X))
            xx = torch.tensor(X[:cut], dtype=torch.float32).to(device)
            pl, _ = net(xx)
            prob = torch.softmax(pl, dim=1)
            ent = float((-(prob * prob.log()).sum(dim=1)).mean().cpu().numpy() / np.log(2))
            acc = float((prob.argmax(dim=1) ==
                         torch.tensor(PI[:cut]).argmax(axis=1)).float().mean().cpu().numpy())

        loss_curve.append(epoch_loss / max(1, seen))
        acc_curve.append(acc)
        ent_curve.append(ent)

    return loss_curve, acc_curve, ent_curve

# ===================== 主流程：Replay Buffer + 对称增强 + 自适应课表 =====================
def _elo_update(ra: float, rb: float, wr: float, games: int, k: float = 32.0):
    expected = 1.0 / (1.0 + 10 ** ((rb - ra) / 400.0))
    delta = k * games * (wr - expected)
    return ra + delta, rb - delta


def run_training_az(
    board_size: int,
    epochs: int,
    cycles: int,
    status: dict,
    append_log,
    is_stopped,
    games_per_cycle=10,
    playouts=320,
    temp_moves=6,
    device="cpu",
    buffer_limit=50000,
    sample_per_cycle=8000,
    use_symmetry=True,
):
    try:
        append_log(f"🚀 mini-AZ：{cycles} 轮 × 每轮自博弈 {games_per_cycle} 局 × 训练 {epochs} epochs")

        m = status.setdefault("metrics", {})
        m.setdefault("loss_curve", [])
        m.setdefault("accuracy_curve", [])
        m.setdefault("entropy_curve", [])
        m.setdefault("cycle_loss_trend", [])
        m.setdefault("cycle_accuracy_trend", [])
        m.setdefault("cycle_entropy_trend", [])
        m.setdefault("cycle_winrate_trend", [])
        m.setdefault("arena_winrate", None)
        m.setdefault("elo_trend", [])
        m.setdefault("elo_current", 1000.0)
        m.setdefault("elo_best", 1000.0)

        net = MiniAZ(in_planes=3, board=board_size, channels=64, blocks=3).to(device)
        best_net = MiniAZ(in_planes=3, board=board_size, channels=64, blocks=3).to(device)
        best_net.load_state_dict(net.state_dict())
        opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-4)

        per_cycle = 100.0 / max(1, cycles)

        for c in range(cycles):
            if is_stopped():
                append_log("⛔ 已请求终止")
                status.update(status="stopped")
                return

            # 更激进的“快启动”课表：第一轮就很快
            ratio = (c + 1) / cycles
            playouts_now   = int(48 + ratio * (min(playouts, 192) - 48))   # 48 → ≤192
            temp_moves_now = max(3, int(10 - 7 * ratio))                   # 10 → 3

            append_log(f"🎮 自博弈 {c+1}/{cycles}：playouts={playouts_now}  temp_moves={temp_moves_now}")

            def _hb(game_idx, total_games, move_no):
                sp_ratio = game_idx / max(1, total_games)
                status["progress"] = int(c * per_cycle + sp_ratio * (0.5 * per_cycle))
                status["last_updated"] = datetime.datetime.now().isoformat()
                status["logs"].append(f"🕹️ 自博弈进度 {game_idx}/{total_games}，moves≈{move_no}")
                if len(status["logs"]) > 2000:
                    status["logs"] = status["logs"][-1000:]

            # 带超时兜底 & 最大步数
            X_raw, PI_raw, Z_raw, global_prior = self_play_games(
                net,
                num_games=games_per_cycle,
                board=board_size,
                playouts=playouts_now,
                temp_moves=temp_moves_now,
                device=device,
                on_progress=_hb,
                max_moves=board_size * board_size,
                mcts_step_timeout=3.0,   # 单步最多 3s，超时就均匀采样兜底
            )
            append_log(f"✅ 生成样本 {len(X_raw)} 条；开始训练…")

            loss_curve, acc_curve, ent_curve = train_epoch(
                net, opt, X_raw, PI_raw, Z_raw, epochs, device=device
            )

            m["loss_curve"] = loss_curve.copy()
            m["accuracy_curve"] = acc_curve.copy()
            m["entropy_curve"] = ent_curve.copy()

            if loss_curve: m["cycle_loss_trend"].append(float(loss_curve[-1]))
            if acc_curve:  m["cycle_accuracy_trend"].append(float(acc_curve[-1]))
            if ent_curve:  m["cycle_entropy_trend"].append(float(ent_curve[-1]))

            status["progress"] = int((c + 1) * per_cycle)
            status["epoch"] = epochs
            status["total"] = epochs
            status["last_updated"] = datetime.datetime.now().isoformat()

            # Arena：20 盘，快速评估
            arena_games = 20
            wr = arena_winrate(net, best_net, board=board_size, games=arena_games, playouts=96, device=device)
            append_log(f"⚖️ Arena 胜率 vs best: {wr:.3f}")

            m["arena_winrate"] = float(wr)
            m["cycle_winrate_trend"].append(float(wr))

            ra = float(m.get("elo_current", 1000.0))
            rb = float(m.get("elo_best", 1000.0))
            new_ra, new_rb = _elo_update(ra, rb, wr, games=arena_games)
            m["elo_current"] = float(new_ra)
            m["elo_best"]    = float(new_rb)
            m["elo_trend"].append(float(new_ra))

            if wr >= 0.55:
                best_net.load_state_dict(net.state_dict())
                best_prior = global_prior
                m["elo_best"] = float(m["elo_current"])
                append_log("🏅 新模型晋升为 best（同步更新 BetaGo 策略）")
            else:
                net.load_state_dict(best_net.state_dict())
                _, _, _, best_prior = self_play_games(
                    best_net,
                    num_games=max(4, games_per_cycle // 2),
                    board=board_size,
                    playouts=96,
                    temp_moves=temp_moves_now,
                    device=device,
                    on_progress=None,
                    max_moves=board_size * board_size,
                    mcts_step_timeout=2.0,
                )
                append_log("↩️ 回滚到 best")

            path = export_policy_prior(best_prior, board_size)
            append_log(f"📤 已导出策略到 {path}")
            status["last_updated"] = datetime.datetime.now().isoformat()

        status.update(status="done")
        append_log("✅ mini-AlphaZero 训练完成")
    except Exception as e:
        status.update(status="error", error=str(e))
        append_log(f"❌ 训练失败: {e}")