import torch
import torch.nn.functional as F
from scripts import trainer, processor

def evaluate_model(board_size=9):
    model = trainer.load_latest_model(board_size)
    X, y = processor.load_and_process_data()
    X = torch.tensor(X, dtype=torch.float)
    y = torch.tensor(y, dtype=torch.float)

    with torch.no_grad():
        pred = model(X)
        loss = F.binary_cross_entropy(pred, y)
        acc = ((pred > 0.5) == y.bool()).float().mean()

    print(f"📊 模型评估: Loss = {loss:.4f}, Accuracy = {acc:.4f}")
