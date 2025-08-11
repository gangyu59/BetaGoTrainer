import json
import torch
import os

# ✅ 导出策略向量为 JSON，供 JS 使用
def export_weights(model, board_size=9, output_path='BetaGo/assets/model_weights.json'):
    with torch.no_grad():
        dummy_input = torch.eye(board_size ** 2 * 3)
        policy_outputs = model(dummy_input)
        policy = policy_outputs.mean(0).tolist()

    output = {
        str(board_size): {
            "policy": [round(p, 5) for p in policy]
        },
        "meta": {
            "version": "v0.1",
            "note": "平均策略导出"
        }
    }

    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2)
    print(f"📤 已保存模型策略至 {output_path}")



# ✅ 加载策略向量（供 JS 使用）
def load_policy_json(board_size=9, model_path="BetaGo/assets/model_weights.json"):
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"⚠️ 未找到权重文件 {model_path}")
    with open(model_path, 'r') as f:
        data = json.load(f)
        return data[str(board_size)]["policy"]



# ✅ 加载 PyTorch state_dict（供训练/评估用）
def load_weights_pt(board_size=9, pt_path="output/model.pt"):
    if not os.path.exists(pt_path):
        raise FileNotFoundError(f"⚠️ 未找到 PyTorch 模型文件 {pt_path}")
    return torch.load(pt_path, weights_only=True)  # ✅ 显式 weights_only
