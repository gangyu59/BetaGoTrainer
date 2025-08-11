# scripts/ml/train_pipeline.py
import datetime, numpy as np, traceback

from scripts.export import export_weights
from scripts.ml.augment_replay import (
    augment_dataset, replay_mix, replay_add_batch, replay_size
)
from scripts.trainer import train_model
from scripts.processor import load_and_process_data  # 你现有的数据读取

def run_training(board_size: int, epochs: int, batch_size: int,
                 status: dict, append_log, is_stopped):
    """
    跨轮训练（监督）：每轮
      1) 读取最新自博弈数据库样本
      2) 8×对称增强
      3) 回放混合
      4) 训练 epochs（train_model 内部持续写 /api/status）
      5) 导出权重给 BetaGo
      6) 写入跨轮柱状图数据（取验证集最终值；若无则取训练末尾）
    """
    try:
        append_log(f"🎯 参数设置：{batch_size} 轮 × 每轮 {epochs} 训练轮次 (board_size={board_size})")

        m = status.setdefault("metrics", {})
        # 单轮曲线容器（train_model 每个 epoch 都会覆盖写入）
        m.setdefault("loss_curve", [])
        m.setdefault("accuracy_curve", [])
        m.setdefault("entropy_curve", [])
        # 跨轮趋势
        m["cycle_loss_trend"] = []
        m["cycle_accuracy_trend"] = []
        m["cycle_entropy_trend"] = []

        model = None
        resume_from = "output/model.pt"

        for cycle in range(batch_size):
            if is_stopped():
                append_log("⛔ 已请求终止，停止训练流程")
                status["status"] = "stopped"
                status["last_updated"] = datetime.datetime.now().isoformat()
                return

            # 1) 读数据
            append_log(f"🔁 第 {cycle+1}/{batch_size} 轮：加载最新自博弈数据…")
            X, y = load_and_process_data(board_size=board_size)
            append_log(f"✅ 加载完成，共 {len(X)} 条样本")
            if len(X) == 0:
                append_log("⚠️ 本轮无有效数据，跳过")
                status["progress"] = int((cycle + 1) * 100 / batch_size)
                status["last_updated"] = datetime.datetime.now().isoformat()
                continue

            # 2) 8× 对称增强
            try:
                X_aug, y_aug = augment_dataset(np.asarray(X), np.asarray(y), board_size)
                append_log(f"🌀 8× 对称增强：{len(X)} → {len(X_aug)}")
            except Exception as e:
                append_log(f"⚠️ 数据增强失败，使用原始数据：{e}")
                X_aug, y_aug = X, y

            # 3) 回放混合（把增强后的样本与历史混合）
            X_train, y_train = replay_mix(np.asarray(X_aug), np.asarray(y_aug))
            append_log(f"🧰 回放混合后训练样本：{len(X_train)}（回放池≈{replay_size()}）")

            # 4) 训练（train_model 内部会持续把完整曲线覆盖写入 status["metrics"]）
            append_log("🚀 开始模型训练（曲线将实时刷新到 /api/status）")
            model, metrics = train_model(
                (X_train, y_train),
                board_size=board_size,
                epochs=epochs,
                log_callback=append_log,
                status=status,
                model=model,
                resume_from=resume_from
            )

            # 5) 导出权重
            append_log("💾 导出模型参数…")
            export_weights(model, board_size=board_size)

            # 6) 回放池加入“原始样本”（未增强）
            replay_add_batch(np.asarray(X), np.asarray(y))

            # 7) 更新跨轮柱状图（优先用验证集最终值；没有就用训练末尾）
            try:
                mm = status["metrics"]
                vlf = None; vaf = None; vef = None
                if isinstance(metrics, dict):
                    vlf = metrics.get("val_loss_final")
                    vaf = metrics.get("val_acc_final")
                    vef = metrics.get("val_entropy_final")

                # 兜底：若没有 val_*，就用训练曲线的末尾
                if vlf is None and mm.get("loss_curve"):     vlf = float(mm["loss_curve"][-1])
                if vaf is None and mm.get("accuracy_curve"): vaf = float(mm["accuracy_curve"][-1])
                if vef is None and mm.get("entropy_curve"):  vef = float(mm["entropy_curve"][-1])

                if vlf is not None: mm["cycle_loss_trend"].append(float(vlf))
                if vaf is not None: mm["cycle_accuracy_trend"].append(float(vaf))
                if vef is not None: mm["cycle_entropy_trend"].append(float(vef))

                loss_str = f"{vlf:.4f}" if isinstance(vlf, (int,float)) else "N/A"
                acc_str  = f"{vaf:.4f}" if isinstance(vaf, (int,float)) else "N/A"
                ent_str  = f"{vef:.4f}" if isinstance(vef, (int,float)) else "N/A"
                append_log(f"📊 本轮收敛（末值）：Loss={loss_str} | Acc={acc_str} | Entropy={ent_str}")
            except Exception as e:
                append_log(f"⚠️ 更新跨轮趋势失败：{e}")

            status["progress"] = int((cycle + 1) * 100 / batch_size)
            status["last_updated"] = datetime.datetime.now().isoformat()

        status["status"] = "done"
        status["last_updated"] = datetime.datetime.now().isoformat()
        append_log("✅ 所有训练周期完成，训练流程结束")

    except Exception as e:
        status["status"] = "error"
        status["error"] = str(e)
        status["last_updated"] = datetime.datetime.now().isoformat()
        append_log(f"❌ 训练失败: {e}")
        traceback.print_exc()
