# run.py
import subprocess
import uvicorn
import webbrowser
import time
import requests
import multiprocessing

from scripts.api import app as fastapi_app

SERVER_URL = "http://127.0.0.1:8000"

def start_server():
    uvicorn.run("scripts.api:app", host="127.0.0.1", port=8000, reload=False)

def wait_for_server(url, timeout=30):
    print("⏳ 等待 FastAPI 服务启动...", end="", flush=True)
    for i in range(timeout):
        try:
            r = requests.get(f"{url}/trainerui/index.html")
            if r.status_code == 200:
                print(" ✅")
                return True
        except:
            pass
        print(".", end="", flush=True)
        time.sleep(1)
    print("\n❌ 等待超时：FastAPI 未启动")
    return False

def main():
    # 启动 FastAPI 服务（单独进程）
    server_process = multiprocessing.Process(target=start_server, daemon=True)
    server_process.start()

    # 等待服务就绪
    if not wait_for_server(SERVER_URL):
        return

    # 打开前端控制台页面
    webbrowser.open(f"{SERVER_URL}/trainerui/index.html")

    print("🚀 服务已启动，请使用网页控制台进行训练。")
    print("🧠 点击页面上的『开始训练』按钮，将触发自动训练闭环。")
    print("📊 所有训练日志与趋势图将在页面中实时展示。")
    print("🔄 可多次进行训练测试，如需退出请关闭控制台窗口。")

    # 阻塞主线程，避免 run.py 退出
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("🛑 已退出")

if __name__ == "__main__":
    main()
