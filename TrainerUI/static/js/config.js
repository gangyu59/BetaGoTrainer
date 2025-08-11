export function getConfig() {
  const boardSize = parseInt(document.getElementById('boardSize').value);
  const epochs = parseInt(document.getElementById('epochs').value);
  const batchSize = parseInt(document.getElementById('batchSize').value);
  const gamesPerCycleEl = document.getElementById('gamesPerCycle');
  const gamesPerCycle = gamesPerCycleEl ? parseInt(gamesPerCycleEl.value) : NaN;
  const source = document.querySelector('input[name="dataSource"]:checked')?.value || "sqlite";

  return {
    board_size: Number.isFinite(boardSize) ? boardSize : 9,
    epochs: Number.isFinite(epochs) ? epochs : 20,
    batch_size: Number.isFinite(batchSize) ? batchSize : 5,
    games_per_cycle: Number.isFinite(gamesPerCycle) ? gamesPerCycle : 10,  // 👈 新增，默认 10
    data_source: source
  };
}
