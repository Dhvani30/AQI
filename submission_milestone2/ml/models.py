"""Define LSTM and GRU modules; input is a (batch, 24, features) tensor and output is a (batch, 24) scaled AQI forecast tensor."""
from __future__ import annotations

import torch
from torch import nn


class LSTMForecaster(nn.Module):
    """Encode a batch-first (batch, 24, n_features) history with a two-layer, 64-unit LSTM, apply 0.2 inter-layer dropout, and map the final recurrent state through a linear head to 24 future AQI outputs."""

    def __init__(self, n_features: int, hidden_size: int = 64, output_steps: int = 24, dropout: float = 0.2) -> None:
        super().__init__()
        self.recurrent = nn.LSTM(
            input_size=n_features,
            hidden_size=hidden_size,
            num_layers=2,
            batch_first=True,
            dropout=dropout,
        )
        self.head = nn.Linear(hidden_size, output_steps)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, (hidden, _) = self.recurrent(x)
        return self.head(hidden[-1])


class GRUForecaster(nn.Module):
    """Encode a batch-first (batch, 24, n_features) history with a two-layer, 64-unit GRU, apply 0.2 inter-layer dropout, and map the final recurrent state through a linear head to 24 future AQI outputs."""

    def __init__(self, n_features: int, hidden_size: int = 64, output_steps: int = 24, dropout: float = 0.2) -> None:
        super().__init__()
        self.recurrent = nn.GRU(
            input_size=n_features,
            hidden_size=hidden_size,
            num_layers=2,
            batch_first=True,
            dropout=dropout,
        )
        self.head = nn.Linear(hidden_size, output_steps)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, hidden = self.recurrent(x)
        return self.head(hidden[-1])
