const puppeteer = require('puppeteer');
const fs = require('fs');
const path = require('path');

const rounds = parseInt(process.argv[2]) || 1;
const boardSize = parseInt(process.argv[3]) || 9;
const url = `http://127.0.0.1:8000/betago/index.html?fromTrainer=1&size=${boardSize}`;

const logPath = path.join(__dirname, '../puppeteer.log');
fs.writeFileSync(logPath, '', 'utf-8');

(async () => {
  const browser = await puppeteer.launch({
    headless: false,  // ✅ 要能看到窗口
    defaultViewport: null,
    args: ['--window-size=1280,800']
  });

  const page = await browser.newPage();

  page.on('console', msg => {
    const text = msg.text();
    console.log('📣 控制台:', text);
    fs.appendFileSync(logPath, `[${new Date().toISOString()}] ${text}\n`);
  });

  try {
    console.log("➡️ 尝试跳转页面...");
    await page.goto(url, { waitUntil: 'networkidle2', timeout: 15000 });

    console.log("🕹️ 等待游戏初始化...");
    await page.waitForFunction(() => window.game && window.game.board && window.AIEval && window.AIEval.startTrainingMode, {
      timeout: 10000,
    });

    console.log("🏁 启动训练模式...");
    await page.evaluate(() => {
      try {
        window.AIEval.startTrainingMode();
      } catch (e) {
        console.error("❌ 启动训练模式失败:", e);
      }
    });

    console.log("⏳ 等待游戏结束...");
    await page.waitForFunction(() => window.gameEnded === true, {
      timeout: 120000,  // 最多等两分钟
    });

    console.log("✅ 自博弈完成");
    await browser.close();
    process.exit(0);
  } catch (err) {
    console.error("🔥 页面跳转或运行失败:", err);
    await page.screenshot({ path: 'error_screenshot.png' });
    await browser.close();
    process.exit(1);
  }
})();
