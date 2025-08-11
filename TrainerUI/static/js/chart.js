// 全局 Chart 对象使用 window.Chart
let lossTrend = [];
let accTrend = [];
let entTrend = [];

// 新增跨轮趋势全局
let cycleLossTrend = [];
let cycleAccTrend = [];
let cycleEntTrend = [];

// ================= 一轮内部收敛曲线 =================
export function updateLossChart(curve) {
  const ctx = document.getElementById('lossChart').getContext('2d');
  if (window.lossChart?.destroy) window.lossChart.destroy();
  window.lossChart = new window.Chart(ctx, {
    type: 'line',
    data: {
      labels: curve.map((_, i) => i + 1),
      datasets: [{
        label: 'Loss (per epoch)',
        data: curve,
        borderWidth: 2,
        fill: false
      }]
    }
  });
}

export function updateAccuracyChart(curve) {
  const ctx = document.getElementById('accuracyChart').getContext('2d');
  if (window.accuracyChart?.destroy) window.accuracyChart.destroy();
  window.accuracyChart = new window.Chart(ctx, {
    type: 'line',
    data: {
      labels: curve.map((_, i) => i + 1),
      datasets: [{
        label: 'Accuracy (per epoch)',
        data: curve,
        borderWidth: 2,
        fill: false
      }]
    }
  });
}

export function updateEntropyChart(curve) {
  const ctx = document.getElementById('entropyChart').getContext('2d');
  if (window.entropyChart?.destroy) window.entropyChart.destroy();
  window.entropyChart = new window.Chart(ctx, {
    type: 'line',
    data: {
      labels: curve.map((_, i) => i + 1),
      datasets: [{
        label: 'Entropy (per epoch)',
        data: curve,
        borderWidth: 2,
        fill: false
      }]
    }
  });
}

// ================= 跨轮智能改进柱状图 =================
export function updateCycleLossChart(curve) {
  const ctx = document.getElementById('cycleLossChart').getContext('2d');
  if (window.cycleLossChart?.destroy) window.cycleLossChart.destroy();
  window.cycleLossChart = new window.Chart(ctx, {
    type: 'bar',
    data: {
      labels: curve.map((_, i) => `Cycle ${i+1}`),
      datasets: [{
        label: 'Loss (final per cycle)',
        data: curve,
        borderWidth: 1
      }]
    }
  });
}

export function updateCycleAccuracyChart(curve) {
  const ctx = document.getElementById('cycleAccuracyChart').getContext('2d');
  if (window.cycleAccuracyChart?.destroy) window.cycleAccuracyChart.destroy();
  window.cycleAccuracyChart = new window.Chart(ctx, {
    type: 'bar',
    data: {
      labels: curve.map((_, i) => `Cycle ${i+1}`),
      datasets: [{
        label: 'Accuracy (final per cycle)',
        data: curve,
        borderWidth: 1
      }]
    }
  });
}

export function updateCycleEntropyChart(curve) {
  const ctx = document.getElementById('cycleEntropyChart').getContext('2d');
  if (window.cycleEntropyChart?.destroy) window.cycleEntropyChart.destroy();
  window.cycleEntropyChart = new window.Chart(ctx, {
    type: 'bar',
    data: {
      labels: curve.map((_, i) => `Cycle ${i+1}`),
      datasets: [{
        label: 'Entropy (final per cycle)',
        data: curve,
        borderWidth: 1
      }]
    }
  });
}

// ================= 动作分布图 =================
let actionChart = null;

export function drawActionChart(distribution) {
  const el = document.getElementById('actionChart');
  if (!el) return;                     // ← 没有就直接跳过
  const ctx = el.getContext('2d');

  if (actionChart?.destroy) actionChart.destroy();

  if (!Array.isArray(distribution)) {
    distribution = Object.entries(distribution)
      .sort((a, b) => Number(a[0]) - Number(b[0]))
      .map(([_, v]) => v);
  }
  const labels = distribution.map((_, i) => `A${i}`);
  actionChart = new window.Chart(ctx, {
    type: 'bar',
    data: { labels, datasets: [{ label: 'Action Prob', data: distribution, borderWidth: 1 }] },
    options: { responsive: true, plugins: { legend: { display: false } } }
  });
}


// ======== Arena 胜率：折线 & 柱状 ========
let winrateLine = null;
let winrateBar  = null;

export function updateWinrateTrendLine(curve) {
  const el = document.getElementById('winrateTrendChart');
  if (!el) return;
  const ctx = el.getContext('2d');
  if (winrateLine?.destroy) winrateLine.destroy();

  winrateLine = new window.Chart(ctx, {
    type: 'line',
    data: {
      labels: curve.map((_, i) => i + 1),
      datasets: [{
        label: 'Arena Winrate (per cycle)',
        data: curve.map(x => Math.round(x * 1000) / 1000),
        borderWidth: 2,
        fill: false
      }]
    },
    options: {
      responsive: true,
      scales: {
        y: { min: 0, max: 1 }
      }
    }
  });
}
//
// export function updateCycleWinrateChart(curve) {
//   const el = document.getElementById('cycleWinrateChart');
//   if (!el) return;
//   const ctx = el.getContext('2d');
//   if (winrateBar?.destroy) winrateBar.destroy();
//
//   winrateBar = new window.Chart(ctx, {
//     type: 'bar',
//     data: {
//       labels: curve.map((_, i) => `Cycle ${i+1}`),
//       datasets: [{
//         label: 'Arena Winrate',
//         data: curve.map(x => Math.round(x * 1000) / 1000),
//         borderWidth: 1
//       }]
//     },
//     options: {
//       responsive: true,
//       scales: {
//         y: { min: 0, max: 1 }
//       },
//       plugins: {
//         legend: { display: true }
//       }
//     }
//   });
// }



// === Elo 折线图 ===
// export function updateEloChart(curve) {
//   const el = document.getElementById('eloChart');
//   if (!el) return;
//   const ctx = el.getContext('2d');
//   if (window.eloChart?.destroy) window.eloChart.destroy();
//   window.eloChart = new window.Chart(ctx, {
//     type: 'line',
//     data: {
//       labels: curve.map((_, i) => `Cycle ${i}`), // 第 0 个是初始化基准
//       datasets: [{
//         label: 'Elo Rating',
//         data: curve,
//         borderWidth: 2,
//         fill: false,
//         tension: 0.2,
//         pointRadius: 2
//       }]
//     },
//     options: {
//       responsive: true,
//       maintainAspectRatio: false,
//       scales: { y: { beginAtZero: false } }
//     }
//   });
// }
//
// // （你已有）Arena 胜率：柱状或折线都行，这里用柱状
// export function updateCycleWinrateChart(curve) {
//   const el = document.getElementById('cycleWinrateChart');
//   if (!el) return;
//   const ctx = el.getContext('2d');
//   if (window.cycleWinrateChart?.destroy) window.cycleWinrateChart.destroy();
//   window.cycleWinrateChart = new window.Chart(ctx, {
//     type: 'bar',
//     data: {
//       labels: curve.map((_, i) => `Cycle ${i+1}`),
//       datasets: [{
//         label: 'Arena Winrate vs Best',
//         data: curve,
//         borderWidth: 1
//       }]
//     },
//     options: {
//       responsive: true,
//       maintainAspectRatio: false,
//       scales: { y: { beginAtZero: true, max: 1 } }
//     }
//   });
// }


// ====== 胜率 + Elo 合并图（柱状 + 折线双轴）======
let performanceChart = null;

export function updatePerformanceChart(winrates = [], elos = []) {
  const el = document.getElementById('performanceChart');
  if (!el) return;

  const labels = (winrates.length ? winrates : elos).map((_, i) => `Cycle ${i+1}`);

  const data = {
    labels,
    datasets: [
      {
        type: 'bar',
        label: 'Arena Winrate',
        data: winrates,
        yAxisID: 'y',
        borderWidth: 1
      },
      {
        type: 'line',
        label: 'Elo Rating',
        data: elos,
        yAxisID: 'y1',
        tension: 0.25,
        pointRadius: 2
      }
    ]
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { display: true },
      tooltip: {
        callbacks: {
          label(ctx) {
            if (ctx.dataset.label === 'Arena Winrate') {
              const v = ctx.parsed.y;
              return `Arena Winrate: ${typeof v === 'number' ? (v*100).toFixed(1)+'%' : '-'}`;
            }
            return `Elo: ${ctx.parsed.y}`;
          }
        }
      }
    },
    scales: {
      y: {                      // 左轴：胜率 0~1
        type: 'linear',
        position: 'left',
        min: 0, max: 1,
        ticks: {
          callback: (v) => `${Math.round(v*100)}%`
        },
        grid: { drawOnChartArea: true }
      },
      y1: {                     // 右轴：Elo（自动范围）
        type: 'linear',
        position: 'right',
        grid: { drawOnChartArea: false }
      }
    }
  };

  if (performanceChart && performanceChart.destroy) performanceChart.destroy();
  performanceChart = new window.Chart(el.getContext('2d'), {
    type: 'bar',
    data,
    options
  });
}
