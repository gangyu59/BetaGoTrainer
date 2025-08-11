/**
 * 完整的围棋游戏逻辑核心
 * 包含：落子规则、吃子逻辑、打劫、弃权、认输、胜负判定等
 */

  window._uploadedThisGame = false;  // 这局是否已经上传到后端
  window.gameEnded = false;          // 这局尚未结束
  window._uploadingThisGame = false;

function initGame(boardSize) {
  window._uploadedThisGame = false;
  window._uploadingThisGame = false;
  window.gameEnded = false;


  // ✅ 清空上局数据
  window.recordedMoves = [];
  stopTimer('black');
  stopTimer('white');

  boardSize = boardSize || window.game.boardSize;

  window.game = {
    boardSize: boardSize,
    board: Array.from({ length: boardSize }, () => Array(boardSize).fill(0)),
    currentPlayer: 'black',
    playerColor: null,
    previousBoard: null,
    passCount: 0,
    koPosition: null,
    capturedStones: {
      black: 0,
      white: 0
    }
  };

  logDebug("✅ 游戏初始化完成");
  logDebug(`📐 当前棋盘尺寸: ${boardSize}`);
}


window.recordedMoves = [];


// 核心落子逻辑
function placeStone(x, y, isRemote = false) {
  logDebug(`\n===== ${isRemote ? '远程' : '本地'}落子 (${x},${y}) =====`);
  logDebug(`当前回合: ${window.game.currentPlayer}`);
  logDebug(`玩家颜色: ${window.game.playerColor}`);

  if (!isRemote && window.gameMode === 'online' && window.game.playerColor !== window.game.currentPlayer) {
    logDebug("⛔ 失败: 不是你的回合", true);
    return false;
  }

  if (!isValidPosition(x, y)) {
    logDebug(`⛔ 无效位置: (${x},${y})`, true);
    return false;
  }

  if (!isRemote && window.isTrainingMode) {  // 👈 只在训练模式下记录
    const boardSize = window.game.boardSize || 9;
    const flatAction = y * boardSize + x;
    const boardCopy = window.game.board.map(row => [...row]);  // ✅ 深拷贝二维数组

    // 保底策略：如果未设置，则使用均匀策略
    let currentPolicy = null;
    if (typeof window.lastPolicy === 'object' && Array.isArray(window.lastPolicy)) {
      currentPolicy = window.lastPolicy.map(p => typeof p === 'number' ? Number(p.toFixed(5)) : 0);
    } else {
      const uniform = 1 / (boardSize * boardSize);
      currentPolicy = Array(boardSize * boardSize).fill(Number(uniform.toFixed(5)));
      console.warn(`⚠️ 没有策略向量，step=${window.game.stepCount} 使用均匀策略`);
    }

    window.recordedMoves.push({
      board: boardCopy,
      action: flatAction,
      player: window.game.currentPlayer,
      policy: currentPolicy
    });
  }

  const newBoard = deepCopyBoard(window.game.board);
  const color = window.game.currentPlayer === 'black' ? 1 : 2;
  newBoard[y][x] = color;

  const opponentColor = color === 1 ? 2 : 1;
  let capturedGroups = [];

  for (const [nx, ny] of getNeighbors(x, y)) {
    if (newBoard[ny][nx] === opponentColor) {
      const group = findGroup(nx, ny, newBoard);
      if (countLiberties(group, newBoard) === 0) {
        capturedGroups.push(group);
      }
    }
  }

  let capturedStones = [];
  capturedGroups.forEach(group => {
    group.forEach(([gx, gy]) => {
      newBoard[gy][gx] = 0;
      capturedStones.push([gx, gy]);
    });
  });

  const currentGroup = findGroup(x, y, newBoard);
  if (countLiberties(currentGroup, newBoard) === 0 && capturedStones.length === 0) {
    logDebug("⛔ 失败: 自杀规则", true);
    return false;
  }

  const newBoardString = JSON.stringify(newBoard);
  if (window.game.previousBoard === newBoardString) {
    logDebug("⛔ 失败: 打劫规则", true);
    return false;
  }

  window.game.previousBoard = JSON.stringify(window.game.board);
  window.game.board = newBoard;

  const captureCount = capturedStones.length;
  if (captureCount > 0) {
    if (color === 1) window.game.capturedStones.black += captureCount;
    else window.game.capturedStones.white += captureCount;
    logDebug(`吃掉 ${captureCount} 颗${color === 1 ? '白' : '黑'}子`);
  }

  window.game.currentPlayer = window.game.currentPlayer === 'black' ? 'white' : 'black';
  window.game.passCount = 0;
  window.game.koPosition = captureCount === 1 ? capturedStones[0] : null;
  window.game.waitingForOpponentPass = false;

  logDebug(`✅ 落子成功: (${x},${y})`);
  logDebug(`新回合: ${window.game.currentPlayer}`);
  logDebug(`提子统计 - 黑:${window.game.capturedStones.black} 白:${window.game.capturedStones.white}`);
  logDebug(`最新棋盘:\n${formatBoardForDebug(newBoard)}`);

  startTimer(window.game.currentPlayer);
  window.lastMove = { x, y };
  window.playStoneSound();
  updateBoardUI();

  if (typeof window.onTurnChanged === 'function') {
    window.onTurnChanged();
  }

  // ✅ 仅在联网模式下同步落子
  if (!isRemote && window.gameMode === 'online' && window.sendMove) {
    window.sendMove({
      x,
      y,
      color: window.game.playerColor,
      currentTurn: window.game.currentPlayer,
      captured: captureCount
    });
  }

  checkGameEnd();
  return true;
}


window.handleMove = function (data) {
  if (window.gameMode !== 'online') return;

  logDebug(`\n===== 处理对手操作 =====`);
  logDebug(`收到数据: ${JSON.stringify(data)}`);

  if (!data) return;

  switch (data.type) {
    case 'restart':
      initGame(window.game.boardSize);
      Object.assign(window.game, {
        board: data.board || createEmptyBoard(window.game.boardSize),
        currentPlayer: data.currentPlayer || 'black',
        playerColor: data.playerColor === 'black' ? 'white' : 'black'
      });

      renderBoard();
      updatePlayerColorInfo();
      startTimer(window.game.currentPlayer);
      document.getElementById("resultBox").style.display = "none";
      document.getElementById("restartBtn").style.display = "none";
      break;

    case 'pass':
      logDebug(`⏭ 对手选择放弃着手（累计 ${window.game.passCount + 1} 次）`);
      window.game.passCount++;
      window.game.waitingForOpponentPass = false;
      window.game.currentPlayer = data.currentTurn || switchTurn(window.game.currentPlayer);
      const passBtn = document.getElementById("passBtn");
      if (passBtn) passBtn.disabled = false;
      if (window.game.passCount >= 2) {
        endGameByPass(data.summary);
      } else {
        updateBoardUI();
      }
      break;

    case 'resign':
      console.log("由Resign结束棋局！");
      endGame(data.winner === 'black' ? '黑方胜（对手认输）' : '白方胜（对手认输）');
      break;

    case 'gameover':
      endGame(data.summary);
      break;

    default:
      if (typeof data.x !== 'number' || typeof data.y !== 'number') {
        logDebug("⛔ 无效的落子数据", true);
        return;
      }

      const stoneColor = data.color === 'black' ? 1 : 2;
      window.game.board[data.y][data.x] = stoneColor;

      if (data.captured > 0) {
        if (stoneColor === 1) {
          window.game.capturedStones.black += data.captured;
        } else {
          window.game.capturedStones.white += data.captured;
        }
      }

      window.game.currentPlayer = data.currentTurn || switchTurn(window.game.currentPlayer);
      window.lastMove = { x: data.x, y: data.y };
      window.game.passCount = 0;

      updateBoardUI();
      checkGameEnd();

      const next = window.game.currentPlayer;
      if (window.aiMode[next]) {
        setTimeout(() => requestAIMove(next), 300);
      }
  }
};

//弃权处理
window.handlePass = function () {
  console.log("🔥 handlePass 被点击");

  if (window.game.waitingForOpponentPass) {
    logDebug("⏸ 请等待对手回应上一次弃权，不能连续弃权", true);
    return;
  }

  const passBtn = document.getElementById("passBtn");
  if (passBtn) passBtn.disabled = true;

  window.game.passCount++;

  if (window.game.passCount >= 2) {
    logDebug("🏁 双方连续弃权，游戏结束");
    checkGameEnd(); // ✅ 触发游戏结束逻辑
    return;
  }

  // 切换回合并继续游戏
  window.game.currentPlayer = switchTurn(window.game.currentPlayer);
  window.game.waitingForOpponentPass = false;

  updateBoardUI();
  startTimer(window.game.currentPlayer);

  // ✅ 如果下一个玩家是 AI，自动触发 AI 行为
  if (window.aiMode[window.game.currentPlayer]) {
    requestAIMove(window.game.currentPlayer);
  }

  logDebug(`🚩 ${window.game.currentPlayer} 回合开始（上一步为 Pass）`);
};


function handleResign() {
  const loser = window.game.currentPlayer;
  const winner = loser === 'black' ? 'white' : 'black';
  const summary = `🏳 ${loser === 'black' ? '⚫ 黑方' : '⚪ 白方'}认输，${winner === 'black' ? '⚫ 黑方' : '⚪ 白方'} 获胜`;
  document.getElementById("resultBox").innerHTML = summary;
  document.getElementById("resultBox").style.display = "block";
  document.getElementById("restartBtn").style.display = "inline-block";
  logDebug(summary);
}

// 辅助函数：获取相邻位置
function getNeighbors(x, y) {
  const directions = [[-1, 0], [1, 0], [0, -1], [0, 1]];
  const neighbors = [];
  const size = window.game.boardSize;

  for (const [dx, dy] of directions) {
    const nx = x + dx;
    const ny = y + dy;
    if (nx >= 0 && nx < size && ny >= 0 && ny < size) {
      neighbors.push([nx, ny]);
    }
  }
  return neighbors;
}

// 辅助函数：查找连通块
function findGroup(x, y, board, visited = new Set()) {
  const color = board[y][x];
  const group = [];
  const stack = [[x, y]];
  const key = `${x},${y}`;

  if (visited.has(key)) return group;
  visited.add(key);

  while (stack.length > 0) {
    const [cx, cy] = stack.pop();
    group.push([cx, cy]);

    for (const [nx, ny] of getNeighbors(cx, cy)) {
      const nKey = `${nx},${ny}`;
      if (!visited.has(nKey) && board[ny][nx] === color) {
        visited.add(nKey);
        stack.push([nx, ny]);
      }
    }
  }

  return group;
}

// 辅助函数：计算气数
function countLiberties(group, board) {
  const libertySet = new Set();
  const size = window.game.boardSize;

  for (const [x, y] of group) {
    for (const [nx, ny] of getNeighbors(x, y)) {
      if (board[ny][nx] === 0) {
        libertySet.add(`${nx},${ny}`);
      }
    }
  }

  return libertySet.size;
}

// 终局判断（连续两次 Pass 触发）
function checkGameEnd() {
  if (window.game.passCount >= 2) {
    endGameByPass();
  }
}

// 弃权终局处理（适用于本地与联网模式）
function endGameByPass(summary = null) {
  const result = calculateScore(); // ⬅️ 你已有的胜负计算逻辑
  const finalSummary = summary || result.summary;

  // ✅ 设置游戏结束状态，防止 AI 继续落子
  window.gameEnded = true;
  console.log("由Pass来结束棋局！");
  endGame(finalSummary); // 展示结果、停表

  // ✅ 联网模式下才通知对方终局
  if (!summary && window.gameMode === 'online' && window.sendMove) {
    window.sendMove({ type: 'gameover', summary: finalSummary });
  }
}

// 游戏结束展示
// function endGame(message) {
//   logDebug(`\n===== 游戏结束 =====`);
//   logDebug(message);
//
//   // ✅ 标记游戏结束，阻止 AI 再下
//   window.gameEnded = true;
//
//   // ✅ 标准化胜负标签
//   let winner = null;
//   let outcomeLabel = null;
//   const match = message.match(/胜者[:：]?\s*(黑|白)/);
//   if (match) {
//     winner = match[1] === '黑' ? 'black' : 'white';
//     outcomeLabel = winner + "_win";
//   }
//
//   if (winner && Array.isArray(window.recordedMoves) && window.recordedMoves.length > 0) {
//     const gameData = {
//       board_size: window.game.boardSize || 9,
//       winner: outcomeLabel,
//       moves: window.recordedMoves.map((move, idx) => ({
//         step: idx,
//         board: move.board,
//         policy: move.policy || [],
//         action: move.action ?? -1,
//         player: move.player || "unknown"
//       }))
//     };
//
//     fetch("/api/save_game", {
//       method: "POST",
//       headers: { "Content-Type": "application/json" },
//       body: JSON.stringify(gameData)
//     })
//     .then(res => res.json())
//     .then(data => console.log("📥 对局已上传至 SQLite", data))
//     .catch(err => console.error("❌ 上传对局失败", err));
//   }
//
//   // ✅ UI 显示
//   const resultBox = document.getElementById("resultBox");
//   if (resultBox) {
//     resultBox.textContent = message;
//     resultBox.style.display = "block";
//   }
//   const restartBtn = document.getElementById("restartBtn");
//   if (restartBtn) {
//     restartBtn.style.display = window.isTrainingMode ? "none" : "block";  // 👈 训练模式下不要显示按钮
//   }
//
//   stopTimer('black');
//   stopTimer('white');
//
//   // ✅ 自动进入下一局（训练模式）
//   if (typeof window.onGameEnd === 'function') {
//     window.onGameEnd();
//   }
// }


function endGame(message) {
  logDebug(`\n===== 游戏结束 =====`);
  logDebug(message);

  // ✅ 标记游戏结束，阻止 AI 再下（供 Playwright / 控制器检测）
  window.gameEnded = true;

  // === 防重复上传控制位（若未初始化则补上）
  if (typeof window._uploadedThisGame === 'undefined') window._uploadedThisGame = false;
  if (typeof window._uploadingThisGame === 'undefined') window._uploadingThisGame = false;

  // ✅ 标准化胜负标签（容错处理）
  let winner = null;
  let outcomeLabel = 'unknown';
  try {
    const match = (message || '').match(/胜者[:：]?\s*(黑|白)/);
    if (match) {
      winner = match[1] === '黑' ? 'black' : 'white';
      outcomeLabel = winner + '_win';
    }
  } catch (_) {
    // ignore
  }

  // ✅ UI 显示（与你原来一致）
  const resultBox = document.getElementById("resultBox");
  if (resultBox) {
    resultBox.textContent = message || '';
    resultBox.style.display = "block";
  }
  const restartBtn = document.getElementById("restartBtn");
  if (restartBtn) {
    // 训练模式下不显示重开按钮；普通模式保持原状
    restartBtn.style.display = window.isTrainingMode ? "none" : "block";
  }

  stopTimer('black');
  stopTimer('white');

  // === 训练模式：只上传一次，不自动重开 ===
  if (window.trainingMode) {
    // 仅当有有效对局数据且没上传过且不在上传中时才触发
    if (
      !window._uploadedThisGame &&
      !window._uploadingThisGame &&
      Array.isArray(window.recordedMoves) &&
      window.recordedMoves.length > 0
    ) {
      // 先置位，避免网络错误导致重复风暴
      window._uploadedThisGame = true;
      window._uploadingThisGame = true;

      const gameData = {
        board_size: window.game?.boardSize || 9,
        winner: outcomeLabel,
        moves: window.recordedMoves.map((move, idx) => ({
          step: idx,
          board: move.board,                        // 维持你现有结构
          policy: move.policy || [],
          action: (move.action ?? -1),
          player: move.player || "unknown"
        }))
      };

      fetch("/api/save_game", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(gameData)
      })
      .then(res => res.json())
      .then(data => {
        console.log("📥 对局已上传至 SQLite", data);
      })
      .catch(err => {
        console.error("❌ 上传对局失败", err);
        // 不清空 _uploadedThisGame，避免再次风暴；最多这局就丢弃
      })
      .finally(() => {
        window._uploadingThisGame = false;
      });
    }

    // 训练模式**不**自动重开，交由外部（控制器/Playwright）关闭页面并开始训练
    return;
  }

  // === 非训练模式（手机/普通使用）：保持你的原行为 ===
  if (typeof window.onGameEnd === 'function') {
    window.onGameEnd();
  }
}



// 辅助函数：深拷贝棋盘
function deepCopyBoard(board) {
  return board.map(row => [...row]);
}

// 辅助函数：位置有效性检查
function isValidPosition(x, y) {
  return x >= 0 &&
         x < window.game.boardSize &&
         y >= 0 &&
         y < window.game.boardSize &&
         window.game.board[y][x] === 0;
}

// 辅助函数：格式化棋盘调试输出
function formatBoardForDebug(board) {
  return board.map((row, y) =>
    row.map((cell, x) => {
      if (window.game.koPosition && x === window.game.koPosition[0] && y === window.game.koPosition[1]) {
        return cell === 0 ? '❌' : cell === 1 ? '●' : '○';
      }
      return cell === 0 ? '·' : cell === 1 ? '●' : '○';
    }).join(' ')
  ).join('\n');
}

// 初始化游戏
initGame(window.game.boardSize);