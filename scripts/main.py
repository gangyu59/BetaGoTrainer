import argparse
import webbrowser
import time
import threading
import app

from scripts import downloader, processor, trainer, export, self_play_runner, evaluate
from scripts import api

app.include_router(api.router)


def open_betago_page():
    url = "http://localhost:8000/BetaGo/index.html"
    print(f"🌐 正在打开 BetaGo 页面: {url}")
    webbrowser.open_new(url)


def run_selfplay_with_browser(rounds, board_size):
    threading.Thread(target=open_betago_page).start()
    print("⌛ 等待 5 秒钟以确保页面加载完成...")
    time.sleep(5)

    self_play_runner.run_self_play(rounds=rounds, board_size=board_size)


def main():
    parser = argparse.ArgumentParser(description="BetaGoTrainer 控制入口")
    parser.add_argument("--mode", type=str, default="train", choices=["train", "selfplay", "export", "evaluate", "train_loop"], help="执行模式")
    parser.add_argument("--board_size", type=int, default=9, help="棋盘大小")
    parser.add_argument("--rounds", type=int, default=1000, help="每轮自博弈局数")
    parser.add_argument("--epochs", type=int, default=50, help="每轮训练轮数")
    parser.add_argument("--batch_size", type=int, default=10, help="循环次数")  # 新增：总共跑多少轮闭环
    args = parser.parse_args()

    if args.mode == "train":
        print(f"📥 加载棋盘大小为 {args.board_size} 的训练数据...")
        data = processor.load_and_process_data(board_size=args.board_size)

        print(f"🚀 开始训练模型，共 {args.epochs} 轮...")
        model, metrics = trainer.train_model(data, board_size=args.board_size, epochs=args.epochs)

        print("💾 正在导出模型参数...")
        export.export_weights(model, board_size=args.board_size)

        print("📊 训练指标摘要:")
        print(f"  - 最终 Loss: {metrics['loss_curve'][-1]:.4f}")
        print(f"  - 最终 Accuracy: {metrics['accuracy_curve'][-1]:.4f}")
        print(f"  - 最终 Entropy: {metrics['entropy_curve'][-1]:.4f}")

    elif args.mode == "train_loop":
        for i in range(args.batch_size):
            print(f"\n🔁 第 {i + 1}/{args.batch_size} 轮闭环训练")
            run_selfplay_with_browser(rounds=args.rounds, board_size=args.board_size)

            print("📥 加载最新数据...")
            data = processor.load_and_process_data(board_size=args.board_size)

            print("🚀 开始训练模型...")
            model, metrics = trainer.train_model(data, board_size=args.board_size, epochs=args.epochs)

            print("💾 导出模型参数...")
            export.export_weights(model, board_size=args.board_size)

            print("📊 训练指标摘要:")
            print(f"  - Loss: {metrics['loss_curve'][-1]:.4f}")
            print(f"  - Accuracy: {metrics['accuracy_curve'][-1]:.4f}")
            print(f"  - Entropy: {metrics['entropy_curve'][-1]:.4f}")

        print("\n✅ 所有闭环训练完成")

    elif args.mode == "selfplay":
        run_selfplay_with_browser(rounds=args.rounds, board_size=args.board_size)

    elif args.mode == "export":
        model = trainer.load_latest_model(args.board_size)
        export.export_weights(model, board_size=args.board_size)

    elif args.mode == "evaluate":
        evaluate.evaluate_model(args.board_size)

    else:
        print("❌ 未知模式:", args.mode)


if __name__ == "__main__":
    main()
