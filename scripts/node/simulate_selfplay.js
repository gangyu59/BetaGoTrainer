// scripts/node/simulate_selfplay.js
const fs = require('fs');
const path = require('path');
const sqlite3 = require('sqlite3').verbose();

const rounds = parseInt(process.argv[2]) || 1;
const boardSize = parseInt(process.argv[3]) || 9;
const DB_PATH = path.join(__dirname, '../../db/game_data.sqlite');

// 生成一个二维数组的棋盘
function createEmptyBoard(size) {
  return Array.from({ length: size }, () => Array(size).fill(0));
}

// 保存对局数据到 SQLite
function saveGameToDB(roundIndex) {
  return new Promise((resolve, reject) => {
    const db = new sqlite3.Database(DB_PATH);

    db.serialize(() => {
      db.run(`
        CREATE TABLE IF NOT EXISTS game_data (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          game_id TEXT,
          step INTEGER,
          board TEXT,
          policy TEXT,
          action TEXT,
          player TEXT,
          winner TEXT,
          board_size INTEGER
        )
      `);

      const gameId = `sim_game_${Date.now()}_${roundIndex}`;
      const stmt = db.prepare(`
        INSERT INTO game_data (game_id, step, board, policy, action, player, winner, board_size)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
      `);

      const flatSize = boardSize * boardSize;
      const winner = 'white_win';  // 固定胜者，模拟用

      for (let step = 0; step < 5; step++) {
        const board = createEmptyBoard(boardSize);
        const policy = Array(flatSize).fill(Number((1 / flatSize).toFixed(5)));
        const action = 40 + step;
        const player = step % 2 === 0 ? 'black' : 'white';

        stmt.run(
          gameId,
          step,
          JSON.stringify(board),
          JSON.stringify(policy),
          JSON.stringify(action),
          player,
          winner,
          boardSize
        );
      }

      stmt.finalize((err) => {
        db.close();
        if (err) reject(err);
        else resolve();
      });
    });
  });
}

// 主入口
(async () => {
  for (let i = 0; i < rounds; i++) {
    await saveGameToDB(i);
  }

  console.log(`✅ 模拟生成 ${rounds} 个对局，共 ${rounds * 5} 步`);
})();
