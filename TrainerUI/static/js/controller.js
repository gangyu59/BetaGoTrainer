import { getConfig } from './config.js';
import { setTraining, updateStatus, setProgress } from './statusPanel.js';
import { sleep } from './utils.js';
import {
  updateLossChart,
  updateAccuracyChart,
  updateEntropyChart,
  drawActionChart,
  updateCycleLossChart,
  updateCycleAccuracyChart,
  updateCycleEntropyChart,
  updatePerformanceChart
  // updateWinrateTrendLine,     // ← 新增
  // updateCycleWinrateChart,     // ← 新增
  // updateEloChart
} from './chart.js';

// ===================== 配置 =====================
const BACKEND_URL = window.location.origin;
let polling = false;
let betagoWindow = null;
let pollingInterval = null;

// ===================== 控制器初始化 =====================
export function initController() {
  const startBtn = document.getElementById('startBtn');
  const stopBtn = document.getElementById('stopBtn');

  startBtn.addEventListener('click', startTraining);
  stopBtn.addEventListener('click', stopTraining);
}

// ===================== 轮询状态 =====================
async function checkStatus() {
  try {
    const res = await fetch(`${BACKEND_URL}/api/status`);
    if (!res.ok) return;

    const data = await res.json();
    const m = data.metrics || {};

    // 单轮曲线：追加新点
    if (Array.isArray(m.loss_curve)) {
      const fresh = m.loss_curve.slice(lastLossN);
      if (fresh.length) {
        lossTrend.push(...fresh);
        updateLossChart(lossTrend);
        lastLossN = m.loss_curve.length;
      }
    }
    if (Array.isArray(m.accuracy_curve)) {
      const fresh = m.accuracy_curve.slice(lastAccN);
      if (fresh.length) {
        accTrend.push(...fresh);
        updateAccuracyChart(accTrend);
        lastAccN = m.accuracy_curve.length;
      }
    }
    if (Array.isArray(m.entropy_curve)) {
      const fresh = m.entropy_curve.slice(lastEntN);
      if (fresh.length) {
        entTrend.push(...fresh);
        updateEntropyChart(entTrend);
        lastEntN = m.entropy_curve.length;
      }
    }

    // ✅ 跨轮趋势：全量覆盖画（👇 新增三段）
    if (Array.isArray(m.cycle_loss_trend) && m.cycle_loss_trend.length) {
      updateCycleLossChart(m.cycle_loss_trend);
    }
    if (Array.isArray(m.cycle_accuracy_trend) && m.cycle_accuracy_trend.length) {
      updateCycleAccuracyChart(m.cycle_accuracy_trend);
    }
    if (Array.isArray(m.cycle_entropy_trend) && m.cycle_entropy_trend.length) {
      updateCycleEntropyChart(m.cycle_entropy_trend);
    }

    // if (Array.isArray(m.cycle_winrate_trend)) {
    //   updateWinrateTrendLine(m.cycle_winrate_trend || []);
    //   updateCycleWinrateChart(m.cycle_winrate_trend || []);
    // }
    //
    //     if (Array.isArray(m.elo_curve) && m.elo_curve.length) {
    //   updateEloChart(m.elo_curve);
    // }
    //
    //
    // console.debug('[winrate]', m.cycle_winrate_trend?.length, m.cycle_winrate_trend?.at?.(-1));

    // ✅ 性能总览（合并图）：胜率 + Elo
    const win = Array.isArray(m.cycle_winrate_trend) ? m.cycle_winrate_trend : [];
    const elo = Array.isArray(m.elo_trend) ? m.elo_trend : [];
    if (win.length || elo.length) {
      updatePerformanceChart(win, elo);
    }

    // 动作分布
    if (m.action_distribution && document.getElementById('actionChart')) {
      drawActionChart(m.action_distribution);
    }

    if (typeof data.progress === 'number') {
      setProgress(data.progress);
    }

  } catch (err) {
    console.error("❌ 轮询状态失败:", err);
  }
}

function startPolling() {
  if (pollingInterval) clearInterval(pollingInterval);
  pollingInterval = setInterval(() => {
    if (polling) checkStatus();
  }, 2000); // 建议 2s 更丝滑
}

function stopPolling() {
  if (pollingInterval) {
    clearInterval(pollingInterval);
    pollingInterval = null;
  }
}

// ===================== 自博弈结束检测 =====================
async function waitForGameEnd(timeoutSec = 300) {
  const interval = 2000;
  const maxTries = (timeoutSec * 1000) / interval;
  let tries = 0;

  return new Promise((resolve) => {
    const checker = setInterval(() => {
      if (!betagoWindow || betagoWindow.closed) {
        clearInterval(checker);
        resolve(false);
      }
      try {
        if (betagoWindow.window && betagoWindow.window.gameEnded === true) {
          clearInterval(checker);
          resolve(true);
        }
      } catch (e) {
        // 忽略跨域错误
      }

      if (++tries > maxTries) {
        clearInterval(checker);
        resolve(false);
      }
    }, interval);
  });
}

// ===================== 图表累积 =====================
let lossTrend = [];
let accTrend = [];
let entTrend = [];

// ===================== 去重计数器（新增） =====================
let lastLogCount = 0;   // 已显示的日志条数（当前未用到可保留）
let lastLossN = 0;      // 已消费的 loss 点数
let lastAccN  = 0;      // 已消费的 acc 点数
let lastEntN  = 0;      // 已消费的 entropy 点数

// ===================== 启动训练 =====================
async function startTraining() {
  const config = getConfig();
  const totalRounds    = config.batch_size ?? 5;   // 循环次数
  const boardSize      = config.board_size ?? 9;   // 棋盘大小
  const epochs         = config.epochs ?? 20;      // 训练 epoch
  const gamesPerCycle  = config.games_per_cycle ?? 10; // 每轮自博弈盘数（新加）

  // 清空趋势与计数器
  lossTrend = []; accTrend = []; entTrend = [];
  lastLogCount = lastLossN = lastAccN = lastEntN = 0;
  updateLossChart(lossTrend); updateAccuracyChart(accTrend); updateEntropyChart(entTrend);

  setTraining(true);
  polling = true;
  startPolling();
  updateStatus(`🔁 准备启动 ${totalRounds} 轮训练，每轮自博弈 ${gamesPerCycle} 局...`);

  // 打开 BetaGo 页面进行自博弈，带上 games 参数
  const fullPath = `${window.location.origin}/betago/index.html?fromTrainer=1&size=${boardSize}&games=${gamesPerCycle}`;
  betagoWindow = window.open(fullPath, "_blank");

  const gameFinished = await waitForGameEnd(300);
  if (!polling) return;

  if (!gameFinished) {
    updateStatus("⚠️ 自博弈超时或失败，放弃本次训练");
    if (betagoWindow && !betagoWindow.closed) betagoWindow.close();
    setTraining(false); stopPolling(); return;
  }

  // ✅ 先关掉页面，避免它继续自动重开/反复上传
  if (betagoWindow && !betagoWindow.closed) betagoWindow.close();
  updateStatus("✅ 自博弈完成，已关闭页面，准备训练...");

  // 触发后端后台训练
  const res = await fetch(`${BACKEND_URL}/api/train`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board_size: boardSize, epochs, batchSize: totalRounds })
  });

  if (!res.ok) {
    updateStatus("❌ 后端训练启动失败");
    setTraining(false); stopPolling(); return;
  }

  updateStatus("🚀 训练已启动，正在实时刷新图表与日志...");
}

// ===================== 停止训练 =====================
async function stopTraining() {
  polling = false;
  stopPolling();
  updateStatus("🛑 正在请求停止...");
  await fetch(`${BACKEND_URL}/api/stop`, { method: 'POST' });
  setTraining(false);

  if (betagoWindow && !betagoWindow.closed) {
    betagoWindow.close();
    updateStatus("🧱 BetaGo 页面已关闭");
  }
}

initController();
