# scripts/az/mcts.py
import math, numpy as np, torch

class Node:
    __slots__ = ("P","N","W","Q","children","terminal","winner")
    def __init__(self, prior):
        self.P = prior  # prior prob
        self.N = 0
        self.W = 0.0
        self.Q = 0.0
        self.children = {}  # a -> Node
        self.terminal = False
        self.winner = 0     # 1/2/0

class MCTS:
    def __init__(self, game, net, board_size=9, c_puct=1.0, dir_epsilon=0.25, dir_alpha=0.15, device="cpu"):
        self.game = game         # 需要实现的棋局接口（见 self_play.py）
        self.net = net
        self.N_ROOT_ADD = 1e-8
        self.c_puct = c_puct
        self.board = board_size
        self.dir_eps = dir_epsilon
        self.dir_alpha = dir_alpha
        self.device = device

    def policy_value(self, state_planes):
        with torch.no_grad():
            x = torch.from_numpy(state_planes).unsqueeze(0).to(self.device)  # (1,C,H,W)
            p_logits, v = self.net(x)
            p = torch.softmax(p_logits, dim=1)[0].cpu().numpy()  # (H*W,)
            v = float(v[0].cpu().numpy())
        return p, v

    def run(self, state, to_play, playouts=200, temperature=1.0):
        """
        返回 π（访问计数归一化），以及采样动作
        """
        root = Node(0.0)
        valid = self.game.legal_moves(state)
        p_prior, _ = self.policy_value(self.game.encode(state, to_play))
        p_prior = p_prior.reshape(self.board, self.board)

        # 只保留合法动作的 prior
        priors = {}
        for (x,y) in valid:
            priors[(x,y)] = float(p_prior[y, x])
        # Dirichlet 噪声
        if len(priors) > 0:
            keys = list(priors.keys())
            noise = np.random.dirichlet([self.dir_alpha]*len(keys))
            for k, n in zip(keys, noise):
                priors[k] = (1 - self.dir_eps) * priors[k] + self.dir_eps * n

        root.children = {a: Node(priors.get(a, 0.0)) for a in valid}

        for _ in range(playouts):
            path = []
            node = root
            s = state
            player = to_play

            # 1) selection
            while node.children:
                # PUCT
                N_sum = sum(ch.N for ch in node.children.values()) + self.N_ROOT_ADD
                best_a, best_u = None, -1e9
                for a, ch in node.children.items():
                    u = ch.Q + self.c_puct * ch.P * math.sqrt(N_sum) / (1 + ch.N)
                    if u > best_u:
                        best_u, best_a = u, a
                path.append((node, best_a, player))
                s = self.game.next_state(s, best_a, player)
                player = 3 - player
                node = ch = node.children[best_a]
                if ch.terminal:
                    break

                if not ch.children:  # leaf
                    break

            # 2) expansion & evaluation
            if not ch.children and not ch.terminal:
                if self.game.is_terminal(s):
                    ch.terminal = True
                    ch.winner = self.game.winner(s)  # 1/2/0
                    z = 0.0 if ch.winner == 0 else (+1.0 if ch.winner == player else -1.0)
                else:
                    p, v = self.policy_value(self.game.encode(s, player))
                    legal = self.game.legal_moves(s)
                    ch.children = {a: Node(float(p.reshape(self.board,self.board)[a[1], a[0]])) for a in legal}
                    z = v  # 从“当前 to_play=player”视角
            else:
                # terminal
                z = 0.0 if ch.winner == 0 else (+1.0 if ch.winner == player else -1.0)

            # 3) backup
            for node_i, a_i, pl_i in reversed(path):
                node_i = node_i.children[a_i]
                node_i.N += 1
                node_i.W += z
                node_i.Q = node_i.W / node_i.N
                z = -z  # 对手视角取反

        # 汇总 π
        visit = np.zeros((self.board, self.board), dtype=np.float32)
        for a, ch in root.children.items():
            visit[a[1], a[0]] = ch.N
        if visit.sum() > 0:
            pi = (visit / visit.sum()).reshape(-1)
        else:
            # 退化为均匀
            pi = np.ones(self.board*self.board, dtype=np.float32) / (self.board*self.board)

        # 依温度采样一个动作
        legal = list(root.children.keys())
        if temperature <= 1e-3:
            # 贪心
            a = max(legal, key=lambda k: root.children[k].N)
        else:
            weights = np.array([root.children[k].N for k in legal], dtype=np.float32)
            weights = weights ** (1.0 / temperature)
            weights = weights / weights.sum()
            idx = np.random.choice(len(legal), p=weights)
            a = legal[idx]

        return pi, a
