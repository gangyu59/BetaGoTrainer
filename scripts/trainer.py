import os
import datetime
import torch
import torch.nn as nn
import numpy as np
from scripts.simple_mlp import SimpleMLP
from scripts.metrics import analyze_meta


def train_model(
    data,
    board_size=9,
    epochs=50,
    log_callback=print,
    status=None,
    model=None,
    resume_from=None,
    batch_size=256,
    lr=1e-3,                 # 初始学习率
    weight_decay=1e-4,
    val_ratio=0.15,
    # ==== 学习率调度 ====
    lr_schedule="onecycle",  # "onecycle" | "plateau"
    sched_factor=0.5,        # 仅 plateau 用
    sched_patience=2,        # 仅 plateau 用
    sched_cooldown=1,        # 仅 plateau 用
    sched_threshold=1e-4,    # plateau / early stop 公用
    sched_min_lr=1e-5,       # 仅 plateau 用
    early_stop=True,
    early_stop_patience=6,   # 连续 N 次 ValLoss 无提升就提前停止
    # ==== 轻量正则 ====
    label_smooth=0.05,       # 标签平滑（0~0.1 建议）
    entropy_target=0.18,     # 目标策略熵（log2）
    entropy_coef=0.10        # 熵不足惩罚强度
):
    X, y = data
    if len(X) == 0:
        raise ValueError("训练数据为空")

    import torch
    import torch.nn as nn
    import numpy as np
    import os, datetime
    from torch.utils.data import TensorDataset, DataLoader

    # ---- 张量化 ----
    X_tensor = torch.tensor(X, dtype=torch.float)
    y_tensor = torch.tensor(y, dtype=torch.float)   # 假设 one-hot（N, C）

    # ---- 复用/恢复模型（跨轮续训）----
    if model is None:
        model = SimpleMLP(input_size=X_tensor.shape[1], output_size=y_tensor.shape[1])
        if resume_from:
            try:
                sd = torch.load(resume_from, map_location="cpu")
                model.load_state_dict(sd, strict=False)
                log_callback(f"🔁 已从 {resume_from} 恢复权重继续训练")
            except Exception as e:
                log_callback(f"⚠️ 恢复权重失败，忽略：{e}")

    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)

    # === one-hot → 类别索引（CE 标签）===
    y_cls_all = y_tensor.argmax(dim=1).long()   # [N]

    # === 训练/验证划分 ===
    n = X_tensor.shape[0]
    idx = torch.randperm(n)
    n_val = max(1, int(n * val_ratio))
    val_idx = idx[:n_val]
    train_idx = idx[n_val:]

    X_tr, y_cls_tr = X_tensor[train_idx], y_cls_all[train_idx]
    X_val, y_cls_val = X_tensor[val_idx], y_cls_all[val_idx]

    ds_tr = TensorDataset(X_tr, y_cls_tr)
    loader = DataLoader(ds_tr, batch_size=min(batch_size, len(ds_tr)), shuffle=True, drop_last=False)

    # === 损失：CrossEntropy（带 label smoothing，老版本自动降级）===
    try:
        ce_loss = nn.CrossEntropyLoss(label_smoothing=float(label_smooth))
        used_ls = float(label_smooth)
    except TypeError:
        ce_loss = nn.CrossEntropyLoss()
        used_ls = 0.0
        log_callback("ℹ️ 当前 PyTorch 不支持 label_smoothing，已自动降级为 0")

    # === 统一 logits（避免末层 Sigmoid 带来的数值问题）===
    def as_logits(raw: torch.Tensor) -> torch.Tensor:
        if torch.is_floating_point(raw) and float(raw.min()) >= 0.0 and float(raw.max()) <= 1.0:
            safe = raw.clamp(1e-6, 1 - 1e-6)
            return torch.log(safe / (1.0 - safe))
        return raw

    # === 验证函数 ===
    def eval_on_val():
        model.eval()
        with torch.no_grad():
            raw = model(X_val)
            logits = as_logits(raw)
            val_loss = ce_loss(logits, y_cls_val).item()
            prob = torch.softmax(logits, dim=1).clamp_min(1e-9)
            pred_cls = prob.argmax(dim=1)
            val_acc = (pred_cls == y_cls_val).float().mean().item()
            val_entropy = float((-prob * prob.log2()).sum(dim=1).mean().item())
        return val_loss, val_acc, val_entropy

    # ==== 学习率调度器 ====
    if lr_schedule == "plateau":
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode='min', factor=sched_factor, patience=sched_patience,
            cooldown=sched_cooldown, threshold=sched_threshold, min_lr=sched_min_lr
        )
        onecycle = False
        log_callback("🗜️ 使用 ReduceLROnPlateau 调度（epoch 级）")
    else:
        # OneCycleLR：批次级调度（更快更稳）
        steps_per_epoch = max(1, len(loader))
        total_steps = steps_per_epoch * epochs
        # 一般把 max_lr 设成初始 lr 的 3~5 倍；div_factor 控制最小 lr
        scheduler = torch.optim.lr_scheduler.OneCycleLR(
            optimizer,
            max_lr=lr * 5.0,
            total_steps=total_steps,
            pct_start=0.3,       # 30% 上升、70% 下降
            div_factor=10.0,     # 初始 lr = max_lr / div_factor
            final_div_factor=100 # 最终 lr = initial / final_div_factor
        )
        onecycle = True
        log_callback("🚀 使用 OneCycleLR 调度（batch 级）")

    best_val = float('inf')
    no_improve = 0

    loss_curve, accuracy_curve, entropy_curve = [], [], []
    lr_curve = []

    # === 训练循环 ===
    for epoch in range(epochs):
        model.train()
        epoch_loss_sum = 0.0
        epoch_H_sum = 0.0
        seen = 0

        for xb, yb_cls in loader:
            raw = model(xb)
            logits = as_logits(raw)
            loss = ce_loss(logits, yb_cls)

            # === 目标熵正则：仅当熵低于目标时轻微惩罚（log2 单位）===
            with torch.no_grad():
                p_batch = torch.softmax(logits, dim=1).clamp_min(1e-9)
                H_batch = (-p_batch * torch.log2(p_batch)).sum(dim=1).mean()
            loss = loss + entropy_coef * torch.relu(entropy_target - H_batch) ** 2

            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimizer.step()

            # OneCycleLR 需要每个 batch step 一次
            if onecycle:
                scheduler.step()

            bs = xb.size(0)
            epoch_loss_sum += loss.item() * bs
            epoch_H_sum += H_batch.item() * bs
            seen += bs

        epoch_loss = epoch_loss_sum / max(1, seen)
        H_epoch = epoch_H_sum / max(1, seen)

        # Plateau 调度：按 val_loss 调整（epoch 级）
        val_loss, val_acc, val_entropy = eval_on_val()
        if not onecycle:
            prev_lr = optimizer.param_groups[0]["lr"]
            scheduler.step(val_loss)
            new_lr = optimizer.param_groups[0]["lr"]
            if new_lr < prev_lr - 1e-12:
                log_callback(f"🔻 LR 降至 {new_lr:.6f}（ValLoss 未提升）")

        # Early Stopping（无论哪种调度）
        improved = val_loss < best_val - sched_threshold
        if improved:
            best_val = val_loss
            no_improve = 0
        else:
            no_improve += 1
            if early_stop and no_improve >= early_stop_patience:
                log_callback(f"⏹️ 早停触发：连续 {no_improve} 次无提升（Best ValLoss: {best_val:.4f}）")
                if status is not None:
                    status["epoch"] = epoch + 1
                    status["progress"] = 100
                    status["last_updated"] = datetime.datetime.now().isoformat()
                break

        # === 用全量数据更新三条曲线（与你前端兼容）===
        with torch.no_grad():
            model.eval()
            raw_full = model(X_tensor)
            logits_full = as_logits(raw_full)
            prob_full = torch.softmax(logits_full, dim=1).clamp_min(1e-9)
            acc_full = (prob_full.argmax(dim=1) == y_cls_all).float().mean().item()
            entropy_full = float((-prob_full * prob_full.log2()).sum(dim=1).mean().item())

        loss_curve.append(float(epoch_loss))
        accuracy_curve.append(float(acc_full))
        entropy_curve.append(float(entropy_full))
        lr_curve.append(float(optimizer.param_groups[0]["lr"]))

        lr_now = optimizer.param_groups[0]["lr"]
        log_callback(
            f"📉 Epoch {epoch+1}/{epochs} - "
            f"TrainLoss: {epoch_loss:.4f} | ValLoss: {val_loss:.4f} | "
            f"TrainAcc(full): {acc_full:.4f} | ValAcc: {val_acc:.4f} | "
            f"H(batch): {H_epoch:.3f} | LS: {used_ls:.2f} | "
            f"LR: {lr_now:.6f}"
        )

        if status is not None:
            m = status.setdefault("metrics", {})
            m["loss_curve"] = loss_curve.copy()
            m["accuracy_curve"] = accuracy_curve.copy()
            m["entropy_curve"] = entropy_curve.copy()
            m["lr_curve"] = lr_curve.copy()
            status["epoch"] = epoch + 1
            if not (early_stop and no_improve >= early_stop_patience):
                status["progress"] = int((epoch + 1) * 100 / epochs)
            status["last_updated"] = datetime.datetime.now().isoformat()

    # === 训练结束：再跑一次验证拿“最终”指标（供跨轮柱状图）===
    final_val_loss, final_val_acc, final_val_entropy = eval_on_val()

    # === 保存权重 ===
    os.makedirs("output", exist_ok=True)
    torch.save(model.state_dict(), "output/model.pt")
    log_callback("💾 模型参数已保存到 output/model.pt")

    meta_info = analyze_meta(meta=[], y_tensor=y_tensor)
    return model, {
        **meta_info,
        "loss_curve": loss_curve,
        "accuracy_curve": accuracy_curve,
        "entropy_curve": entropy_curve,
        "lr_curve": lr_curve,
        "val_loss_final": float(final_val_loss),
        "val_acc_final": float(final_val_acc),
        "val_entropy_final": float(final_val_entropy),
    }


def load_latest_model(board_size):
    model = SimpleMLP(input_size=board_size**2 * 3, output_size=board_size**2)
    model.load_state_dict(load_weights_pt(board_size))
    return model


def load_weights_pt(board_size=9, path="output/model.pt"):
    if not os.path.exists(path):
        raise FileNotFoundError(f"❌ 未找到模型参数文件：{path}")
    return torch.load(path)
