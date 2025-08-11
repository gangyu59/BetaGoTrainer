const { chromium } = require('playwright');
const path = require('path');

const BROWSER_TIMEOUT = 180_000; // 3分钟
const PAGE_TIMEOUT = 60_000; // 页面加载最多 1 分钟
const WAIT_INTERVAL = 2000; // 每轮检查间隔
const MAX_WAIT_ROUNDS = BROWSER_TIMEOUT / WAIT_INTERVAL;

(async () => {
  const boardSize = process.argv[2] || 9;
  const pageURL = `http://127.0.0.1:8000/betago/index.html?fromTrainer=1&size=${boardSize}`;
  console.log(`🌐 打开棋盘页面: ${pageURL}`);

  const browser = await chromium.launch({ headless: true }); // 如需调试可设为 false
  const context = await browser.newContext();
  const page = await context.newPage();

  let consoleLogs = [];

  page.on('console', msg => {
    const text = msg.text();
    consoleLogs.push(text);
    console.log(`📢 页面日志: ${text}`);
  });

  try {
    await page.goto(pageURL, { timeout: PAGE_TIMEOUT });
    console.log('✅ 页面加载完成');

    let isGameEnded = false;
    for (let i = 0; i < MAX_WAIT_ROUNDS; i++) {
      const ended = await page.evaluate(() => {
        return window?.gameEnded === true;
      });

      if (ended) {
        isGameEnded = true;
        console.log('✅ 棋局已结束');
        break;
      }

      console.log(`⏳ 等待自博弈完成: 第 ${i + 1} 次`);
      await new Promise(r => setTimeout(r, WAIT_INTERVAL));
    }

    if (!isGameEnded) {
      console.warn('⚠️ 超时退出：棋局仍未结束');
    }
  } catch (err) {
    console.error('❌ 出错:', err.message);
  } finally {
    await browser.close();
    console.log('🛑 浏览器已关闭');
  }

  // 检查是否有数据写入
  if (consoleLogs.some(log => log.includes('✅ 自博弈完成'))) {
    process.exit(0); // 正常退出
  } else {
    process.exit(1); // 标记失败
  }
})();
