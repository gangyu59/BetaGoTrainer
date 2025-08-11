let training = false;

export function updateStatus(text) {
  const output = document.getElementById('statusOutput');
  if (output) {
    // 如果已有内容，就换行追加；否则直接设定
    output.value += (output.value ? '\n' : '') + text;
    output.scrollTop = output.scrollHeight;
  }
}

export function setTraining(flag) {
  training = flag;
  document.getElementById('startBtn').disabled = flag;
  document.getElementById('stopBtn').disabled = !flag;
}

export function setProgress(progress) {
  const bar = document.getElementById('progressBar');
  if (bar) {
    bar.style.width = `${progress}%`;
    bar.textContent = `${progress}%`;
  }
}
