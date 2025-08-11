# ml/augment_replay.py
import numpy as np
from collections import deque

# ===== 回放池配置（样本级） =====
REPLAY_MAX_SAMPLES = 50_000
REPLAY_MIX_RATIO   = 0.5   # 训练时：当前样本 : 回放样本 = 1 : ratio

# 样本级回放池（两个并行队列）
_replay_X = deque(maxlen=REPLAY_MAX_SAMPLES)
_replay_y = deque(maxlen=REPLAY_MAX_SAMPLES)

def replay_size() -> int:
    return len(_replay_X)

def replay_clear():
    _replay_X.clear()
    _replay_y.clear()

def replay_add_batch(X: np.ndarray, y: np.ndarray) -> None:
    """把样本逐条推进回放池（受 maxlen 限制自动弹出旧样本）"""
    for i in range(len(X)):
        _replay_X.append(np.asarray(X[i]))
        _replay_y.append(np.asarray(y[i]))

def replay_mix(X: np.ndarray, y: np.ndarray, ratio: float = REPLAY_MIX_RATIO, rng=np.random):
    """按样本级混合：当前 + 随机采样的回放样本"""
    if ratio <= 0 or len(_replay_X) == 0:
        return X, y
    n_cur = len(X)
    n_add = min(int(n_cur * ratio), len(_replay_X))
    idxs  = rng.choice(len(_replay_X), size=n_add, replace=False)
    X_hist = np.stack([_replay_X[i] for i in idxs], axis=0)
    y_hist = np.stack([_replay_y[i] for i in idxs], axis=0)
    X_mix  = np.concatenate([X, X_hist], axis=0)
    y_mix  = np.concatenate([y, y_hist], axis=0)
    p = rng.permutation(len(X_mix))   # 打乱
    return X_mix[p], y_mix[p]

# ===== 8× 棋盘对称增强 =====
def _infer_channels(input_dim: int, board_size: int) -> int:
    hw = board_size * board_size
    return max(1, input_dim // hw)

def _apply_transform_board(arr_hw_or_chw, fn):
    if arr_hw_or_chw.ndim == 2:
        return fn(arr_hw_or_chw)
    elif arr_hw_or_chw.ndim == 3:
        C, H, W = arr_hw_or_chw.shape
        out = np.empty_like(arr_hw_or_chw)
        for c in range(C):
            out[c] = fn(arr_hw_or_chw[c])
        return out
    raise ValueError("unexpected ndim")

def _all_symmetries(x_flat: np.ndarray, y_flat: np.ndarray, board_size: int, C: int):
    H = W = board_size
    x_chw = x_flat.reshape(C, H, W)
    y_hw  = y_flat.reshape(H, W)
    outs = []
    for k in (0, 1, 2, 3):
        def rot(m): return np.rot90(m, k=k)
        xr = _apply_transform_board(x_chw, rot)
        yr = _apply_transform_board(y_hw, rot)
        outs.append((xr.reshape(-1), yr.reshape(-1)))
        def flp(m): return np.fliplr(m)
        xrf = _apply_transform_board(xr, flp)
        yrf = _apply_transform_board(yr, flp)
        outs.append((xrf.reshape(-1), yrf.reshape(-1)))
    return outs  # 8 个

def augment_dataset(X: np.ndarray, y: np.ndarray, board_size: int):
    """X:[N,D] y:[N,HW] → 增强 8 倍"""
    if len(X) == 0:
        return X, y
    N, D = X.shape
    HW = y.shape[1]
    assert HW == board_size * board_size, "y 维度应为 H*W"
    C = _infer_channels(D, board_size)
    X_out, y_out = [], []
    for i in range(N):
        for xa, ya in _all_symmetries(X[i], y[i], board_size, C):
            X_out.append(xa); y_out.append(ya)
    return np.stack(X_out, 0), np.stack(y_out, 0)
