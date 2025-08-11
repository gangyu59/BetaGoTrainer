# scripts/az/self_play.py
import time
import numpy as np
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from scripts.az.mcts import MCTS

class Go9Env:
    def __init__(self, board=9):
        self.B = board

    def encode(self, state, to_play):
        me  = (state == to_play).astype(np.float32)
        opp = (state == (3 - to_play)).astype(np.float32)
        one = np.ones_like(me, dtype=np.float32)
        return np.stack([me, opp, one], axis=0)

    def legal_moves(self, state):
        B = self.B
        return [(x, y) for y in range(B) for x in range(B) if state[y, x] == 0]

    def next_state(self, state, move, player):
        x, y = move
        ns = state.copy()
        ns[y, x] = player
        return ns

    def is_terminal(self, state):
        return (state == 0).sum() == 0

    def winner(self, state):
        c1 = (state == 1).sum()
        c2 = (state == 2).sum()
        if c1 == c2: return 0
        return 1 if c1 > c2 else 2


def _mcts_step_with_timeout(mcts, state, to_play, playouts, temperature,
                            timeout_s=3.0, board=9):
    """
    单步 MCTS 搜索加超时保护：超时则退化为合法点均匀策略，避免卡死。
    """
    def _run():
        return mcts.run(state, to_play, playouts=playouts, temperature=temperature)

    with ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(_run)
        try:
            return fut.result(timeout=timeout_s)
        except TimeoutError:
            # 均匀 fallback
            legal = mcts.game.legal_moves(state)
            if not legal:
                # 无合法：退化 π
                uni = np.ones(board * board, dtype=np.float32) / (board * board)
                return uni, None
            pi = np.zeros((board, board), dtype=np.float32)
            for (x, y) in legal:
                pi[y, x] = 1.0 / len(legal)
            pi = pi.reshape(-1)
            # 随机一个合法动作
            idx = np.random.choice(len(legal))
            a = legal[idx]
            return pi, a
        except Exception:
            # 任何异常都兜底均匀
            legal = mcts.game.legal_moves(state)
            pi = np.ones(board * board, dtype=np.float32) / (board * board)
            a = legal[0] if legal else None
            return pi, a


def self_play_games(
    net,
    num_games,
    board,
    playouts,
    temp_moves,
    device="cpu",
    on_progress=None,
    max_moves=None,
    mcts_step_timeout=3.0,   # 单步 MCTS 超时（秒）
):
    env = Go9Env(board)
    X, PI, Z = [], [], []

    pi_sum = None
    pi_count = 0
    if max_moves is None:
        max_moves = board * board

    for g in range(num_games):
        s = np.zeros((board, board), dtype=np.int8)
        states, policies, players = [], [], []
        to_play = 1
        mcts = MCTS(env, net, board, c_puct=1.5, device=device)
        move_no = 0

        while True:
            tau = 1.0 if move_no < temp_moves else 1e-3

            # 带超时保护的 MCTS 一步
            pi, a = _mcts_step_with_timeout(
                mcts, s, to_play,
                playouts=playouts, temperature=tau,
                timeout_s=mcts_step_timeout, board=board
            )

            # 累加 π（用于导出平均策略）
            if pi_sum is None:
                pi_sum = pi.astype(np.float64)
            else:
                pi_sum += pi
            pi_count += 1

            states.append(s.copy())
            policies.append(pi)
            players.append(to_play)

            if a is None:
                # 无合法或异常，直接终局
                winner = env.winner(s)
                for idx in range(len(states)):
                    if winner == 0:
                        z = 0
                    else:
                        z = 1 if players[idx] == winner else -1
                    X.append(states[idx]); PI.append(policies[idx]); Z.append(z)
                break

            s = env.next_state(s, a, to_play)
            to_play = 3 - to_play
            move_no += 1

            # 心跳：每 6 步报告一次
            if on_progress is not None and (move_no % 6 == 0):
                try:
                    on_progress(g, num_games, move_no)
                except Exception:
                    pass

            # 终止条件
            if env.is_terminal(s) or move_no >= max_moves:
                winner = env.winner(s)
                for idx in range(len(states)):
                    if winner == 0:
                        z = 0
                    else:
                        z = 1 if players[idx] == winner else -1
                    X.append(states[idx]); PI.append(policies[idx]); Z.append(z)
                break

        # 每局结束也心跳一次
        if on_progress is not None:
            try:
                on_progress(g + 1, num_games, move_no)
            except Exception:
                pass

    global_prior = (pi_sum / max(1, pi_count)).astype(np.float32) if pi_sum is not None \
                   else np.ones(board * board, dtype=np.float32) / (board * board)
    return X, PI, Z, global_prior
