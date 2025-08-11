# scripts/az/model.py
import torch, torch.nn as nn, torch.nn.functional as F

class Resid(nn.Module):
    def __init__(self, ch):
        super().__init__()
        self.c1 = nn.Conv2d(ch, ch, 3, padding=1, bias=False)
        self.b1 = nn.BatchNorm2d(ch)
        self.c2 = nn.Conv2d(ch, ch, 3, padding=1, bias=False)
        self.b2 = nn.BatchNorm2d(ch)
    def forward(self, x):
        y = F.relu(self.b1(self.c1(x)))
        y = self.b2(self.c2(y))
        return F.relu(x + y)

class MiniAZ(nn.Module):
    """
    极简 AlphaZero 网络：stem + K 个残块，policy/value 两个头
    输入: (B, C, H, W)  — C 推荐 3: 我方、对方、常数1
    输出: policy logits (B, H*W), value in (-1,1) (B,1)
    """
    def __init__(self, in_planes=3, board=9, channels=64, blocks=3):
        super().__init__()
        self.board = board
        self.stem = nn.Conv2d(in_planes, channels, 3, padding=1, bias=False)
        self.bn0  = nn.BatchNorm2d(channels)
        self.blocks = nn.ModuleList([Resid(channels) for _ in range(blocks)])
        # policy head
        self.p_conv = nn.Conv2d(channels, 2, 1, bias=False)
        self.p_bn   = nn.BatchNorm2d(2)
        self.p_fc   = nn.Linear(2*board*board, board*board)
        # value head
        self.v_conv = nn.Conv2d(channels, 1, 1, bias=False)
        self.v_bn   = nn.BatchNorm2d(1)
        self.v_fc1  = nn.Linear(board*board, channels)
        self.v_fc2  = nn.Linear(channels, 1)

    def forward(self, x):
        x = F.relu(self.bn0(self.stem(x)))
        for b in self.blocks:
            x = b(x)
        # policy
        p = F.relu(self.p_bn(self.p_conv(x)))
        p = p.view(p.size(0), -1)
        p = self.p_fc(p)  # logits
        # value
        v = F.relu(self.v_bn(self.v_conv(x)))
        v = v.view(v.size(0), -1)
        v = F.relu(self.v_fc1(v))
        v = torch.tanh(self.v_fc2(v))
        return p, v
