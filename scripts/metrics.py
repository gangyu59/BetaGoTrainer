import numpy as np
from collections import Counter
from scripts.utils import to_json_safe

def analyze_meta(meta, y_tensor):
    """
    分析训练数据的统计信息：
    - action 分布（policy）
    - winrate（如果 meta 中有 winner 字段）
    - 标签准确率 / 熵（用于可视化）
    """
    result = {}

    # 🎯 动作分布
    y_np = y_tensor.numpy()
    action_counts = y_np.sum(axis=0)
    result["action_distribution"] = {
        i: int(v) for i, v in enumerate(action_counts) if v > 0
    }

    # 🎯 平均准确率（one-hot 标签预测）
    pred_actions = (y_np > 0.5).astype(np.int32)
    true_actions = y_np.astype(np.int32)
    accuracy = (pred_actions == true_actions).sum() / true_actions.size
    result["accuracy"] = float(f"{accuracy:.4f}")

    # 🎯 策略熵（对模型输出）
    entropy = -np.sum(y_np * np.log2(y_np + 1e-9)) / y_np.shape[0]
    result["entropy"] = float(f"{entropy:.4f}")

    # 🎯 胜率（如果 meta 中含有 winner 字段）
    if isinstance(meta, list) and len(meta) > 0 and all("winner" in m for m in meta):
        total = len(meta)
        wins = sum(1 for m in meta if m["winner"] == m["player"])
        result["winrate"] = float(f"{wins / total:.4f}")

    return to_json_safe(result)

