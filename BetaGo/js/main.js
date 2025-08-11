(function () {
  const params = new URLSearchParams(window.location.search);
  const fromTrainerUI = params.get("fromTrainer") === "1";
  window.isTrainingMode = fromTrainerUI;

  // 控制台切换（移动端浮动控制台）
  function toggleConsole() {
    const panel = document.getElementById("mobile-console");
    if (panel) {
      panel.style.display = (panel.style.display === "none" || panel.style.display === "") ? "block" : "none";
    }
  }
  window.toggleConsole = toggleConsole;

  // 重写 console 输出到浮动控制台
  const originalConsole = { ...console };
  window.console = {
    log: (...args) => {
      originalConsole.log(...args);
      const el = document.getElementById('console-log');
      if (el) el.innerHTML += `<div style="color:#0f0">${args.join(' ')}</div>`;
    },
    error: (...args) => {
      originalConsole.error(...args);
      const el = document.getElementById('console-log');
      if (el) el.innerHTML += `<div style="color:#f00">${args.join(' ')}</div>`;
    },
    warn: (...args) => {
      originalConsole.warn(...args);
      const el = document.getElementById('console-log');
      if (el) el.innerHTML += `<div style="color:#ff0">${args.join(' ')}</div>`;
    }
  };

  // 默认 AI 控制状态（会被训练模式覆盖）
  window.aiMode = window.aiMode || { black: false, white: false };

  document.addEventListener('DOMContentLoaded', () => {
    window.gameMode = window.gameMode || 'local';
    const boardSize = parseInt(params.get("size")) || 9;
    initGame(boardSize); // ✅ 正确初始化游戏状态

    if (fromTrainerUI) {
      // ✅ 来自训练控制台
      window.aiMode = { black: true, white: true };
      window.game.playerColor = 'black';

      renderBoard();
      updatePlayerColorInfo();
      startTimer(window.game.currentPlayer);
      hideConnectionInfo();

      if (window.aiMode[window.game.currentPlayer]) {
        requestAIMove(window.game.currentPlayer);
      }

      console.log("🤖 来自训练控制台，已自动启动 AI vs AI 模式");
    } else {
      // ✅ 普通本地人机对弈
      const color = prompt("你想执黑（b）还是白（w）？", "b").toLowerCase() === 'w' ? 'white' : 'black';
      window.game.playerColor = color;
      window.aiMode = {
        black: color === 'white',
        white: color === 'black'
      };

      renderBoard();
      updatePlayerColorInfo();
      startTimer(window.game.currentPlayer);
      hideConnectionInfo();

      if (window.aiMode[window.game.currentPlayer]) {
        requestAIMove(window.game.currentPlayer);
      }

      console.log(`🎮 本地人机对弈启动，玩家执 ${color}`);
    }

    console.log("系统启动完成 ✅");
  });

  // ✅ 自动连局（用于训练模式）
  window.onGameEnd = function () {
    if (window.isTrainingMode) {
      console.log("🏁 当前局结束，准备自动开始下一局...");

      // ✅ Puppeteer 就靠它判断是否结束
      window.gameEnded = true;

      setTimeout(() => {
        restartGame(window.game.boardSize);

        setTimeout(() => {
          const current = window.game.currentPlayer;
          if (window.aiMode[current]) {
            console.log(`🤖 新局开始，AI 执 ${current} 自动落子`);
            requestAIMove(current);
          }
        }, 500);
      }, 1000);
    }
  };
})();




// window.loadModel = async function () {
//   const res = await fetch('assets/model_weights.json');
//   const json = await res.json();
//   window.modelWeights = json;
//   console.log("✅ 模型权重加载完成");
// };

// ==== 更稳的模型加载（失败兜底 + 防缓存）====
window.loadModel = async function () {
  try {
    const bust = `v=${Date.now()}`; // 简单防缓存
    const res = await fetch(`assets/model_weights.json?${bust}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    window.modelWeights = await res.json();
    console.log("✅ 模型权重加载完成");
  } catch (e) {
    console.error("❌ 模型权重加载失败：", e);
    window.modelWeights = null; // 触发上面的均匀策略兜底
  }
};


window.addEventListener("DOMContentLoaded", async () => {
  await window.loadModel();
});

/** 手动控制按钮：切换当前玩家是否启用 AI */
function toggleAIPlayer() {
  const myColor = window.game.playerColor;
  const btn = document.getElementById('aiBtn');

  window.aiMode[myColor] = !window.aiMode[myColor];
  const isAIOn = window.aiMode[myColor];

  btn.textContent = isAIOn ? '停止AI' : 'AI棋手';
  btn.classList.toggle('ai-active', isAIOn);

  logDebug(`${myColor} 方 AI 模式 ⇒ ${isAIOn ? '开启' : '关闭'}`);

  if (isAIOn && window.game.currentPlayer === myColor) {
    requestAIMove(myColor);
  }
}

/** AI 执行一次落子或 Pass（带延迟） */
function requestAIMove(color) {
  setTimeout(() => {
    if (!window.aiMode[color]) return;

    const move = AIAgent.getNextMove(window.game.board, color);
    if (!move) {
      handlePass();
    } else {
      placeStone(move.x, move.y);
    }
  }, 300); // 防止 UI 卡顿
}

/** 回合变更后自动触发 AI */
window.onTurnChanged = function () {
  const next = window.game.currentPlayer;
  if (window.aiMode[next]) {
    requestAIMove(next);
  }
};
