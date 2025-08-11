// =============== 全局接口 ===============
// window.AIAgent = {
//   getNextMove: function(board, color) {
//     const size = board.length;
//     const weights = window.modelWeights?.[size]?.policy;
//
//     let policy = [];
//
//     if (weights && weights.length === size * size) {
//       policy = weights.map(p => typeof p === 'number' ? Number(p.toFixed(5)) : 0);
//     } else {
//       // ✅ 默认策略：均匀分布
//       const uniform = 1 / (size * size);
//       policy = Array(size * size).fill(Number(uniform.toFixed(5)));
//       console.warn("⚠️ 使用默认均匀策略");
//     }
//
//     // ✅ 始终设置 window.lastPolicy
//     window.lastPolicy = policy;
//
//     // ➤ 选出合法点
//     const legalMoves = [];
//     for (let y = 0; y < size; y++) {
//       for (let x = 0; x < size; x++) {
//         const index = y * size + x;
//         if (board[y][x] === 0 && window.AIEval.isValidMove(board, x, y, color)) {
//           legalMoves.push({ x, y, prob: policy[index] });
//         }
//       }
//     }
//
//     if (legalMoves.length === 0) return null;
//
//     // ➤ 根据概率分布采样
//     const total = legalMoves.reduce((sum, move) => sum + move.prob, 0);
//     let r = Math.random() * total;
//     for (const move of legalMoves) {
//       r -= move.prob;
//       if (r <= 0) return { x: move.x, y: move.y };
//     }
//
//     return legalMoves[0];
//   }
// };

// ==== 更健壮的 AI 采样（支持两种 JSON 结构 + 合法集归一化 + 防 0 兜底 + 可选温度）====
window.AIAgent = {
  getNextMove: function (board, color) {
    const size = board.length;

    // 1) 兼容两种 JSON 结构：{9:{policy:[]}} 或 {policy:[]}
    let weights = null;
    if (window.modelWeights) {
      if (window.modelWeights[size]?.policy) {
        weights = window.modelWeights[size].policy;
      } else if (Array.isArray(window.modelWeights.policy)) {
        weights = window.modelWeights.policy;
      }
    }

    // 2) 读取可选温度（Trainer 可通过 URL 传 ?temp=0.8；普通用户不用管）
    const params = new URLSearchParams(location.search);
    const tempParam = parseFloat(params.get("temp"));
    const temperature = Number.isFinite(tempParam) && tempParam > 0 ? tempParam : 1.0;

    // 3) 基础策略向量（长度= size*size），并清洗非法数值
    const N = size * size;
    let policy = new Array(N).fill(0);
    if (Array.isArray(weights) && weights.length === N) {
      for (let i = 0; i < N; i++) {
        const v = weights[i];
        policy[i] = Number.isFinite(v) && v > 0 ? v : 0; // 负值/NaN 置 0
      }
    } else {
      // ✅ 权重缺失：均匀策略
      const u = 1 / N;
      policy.fill(u);
      console.warn("⚠️ 使用默认均匀策略：未找到匹配棋盘大小的权重");
    }

    // ✅ 始终记录完整策略（原尺度，便于调试）
    window.lastPolicy = policy.slice();

    // 4) 构造合法动作集（只在合法集上做温度和归一化）
    const legalMoves = [];
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const idx = y * size + x;
        if (board[y][x] === 0 && window.AIEval.isValidMove(board, x, y, color)) {
          legalMoves.push({ x, y, idx });
        }
      }
    }
    if (legalMoves.length === 0) return null;

    // 5) 温度缩放（temperature=1 等价于不变；<1 更贪心，>1 更发散）
    //    这里用幂运算近似 softmax 温控：p_i^(1/T)
    let sum = 0;
    for (const m of legalMoves) {
      const p = policy[m.idx];
      const scaled = temperature === 1 ? p : Math.pow(p, 1 / temperature);
      m.prob = Number.isFinite(scaled) && scaled > 0 ? scaled : 0;
      sum += m.prob;
    }

    // 6) 归一化 + 防 total≈0 兜底（全部极小 → 均匀）
    if (sum <= 1e-12) {
      const u = 1 / legalMoves.length;
      for (const m of legalMoves) m.prob = u;
    } else {
      for (const m of legalMoves) m.prob /= sum;
    }

    // 7) 多项式采样
    let r = Math.random();
    for (const m of legalMoves) {
      r -= m.prob;
      if (r <= 0) return { x: m.x, y: m.y };
    }
    // 极小数误差兜底
    const last = legalMoves[legalMoves.length - 1];
    return { x: last.x, y: last.y };
  }
};



window.HeuristicAgent = {
  getNextMove: function(board, color) {
    // 0. 计时开始
    const startTime = Date.now();

    // 1. 开局策略（快速响应）
    if (this._isOpeningPhase(board)) {
      const cornerMove = this._getCornerMove(board, color);
      if (cornerMove) return cornerMove;
    }

    // 2. MCTS搜索（带超时控制）
    let mctsMove;
    try {
      mctsMove = this._runWithTimeout(() => {
        return window.MCTS.search(board, color, {
          simulations: 100,  // 增加模拟次数
          exploration: 1.4,
          timeout: 28000      // 预留2秒给后续处理
        });
      }, 30000); // 总超时30秒
    } catch (e) {
      console.error("MCTS搜索出错:", e);
    }

    // 3. 结果处理
    return mctsMove || this._getRandomValidMove(board, color); // 确保返回合法走子
  },

  // =============== 私有方法 ===============
  _isOpeningPhase: function(board) {
    // 更高效的开局判断
    let stoneCount = 0;
    for (let y = 0; y < board.length && stoneCount < 10; y++) {
      for (let x = 0; x < board.length && stoneCount < 10; x++) {
        if (board[y][x] !== 0) stoneCount++;
      }
    }
    return stoneCount < 10;
  },

  _getCornerMove: function(board, color) {
    const size = board.length;
    const corners = [
      [3, 3], [size-4, 3],
      [3, size-4], [size-4, size-4],
      [2, 2], [size-3, 2],      // 增加星位点
      [2, size-3], [size-3, size-3]
    ];

    for (let i = 0; i < corners.length; i++) {
      const [x, y] = corners[i];
      if (board[y][x] === 0 && window.AIEval.isValidMove(board, x, y, color)) {
        return {x, y};
      }
    }
    return null;
  },

  _getRandomValidMove: function(board, color) {
    // 只返回合法走子（重要改进！）
    const empties = [];
    for (let y = 0; y < board.length; y++) {
      for (let x = 0; x < board.length; x++) {
        if (board[y][x] === 0 && window.AIEval.isValidMove(board, x, y, color)) {
          empties.push({x, y});
        }
      }
    }
    return empties.length > 0 ? empties[Math.floor(Math.random() * empties.length)] : null;
  },

  _runWithTimeout: function(fn, timeoutMs) {
    // 简单的超时控制
    const start = Date.now();
    const endTime = start + timeoutMs;

    let result;
    while (Date.now() < endTime) {
      result = fn();
      if (result !== undefined) break;
    }
    return result;
  }
};