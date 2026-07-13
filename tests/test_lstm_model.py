"""Tests for the PyTorch LSTM model and training loop.

Uses tiny random tensors; these tests run in a few seconds on CPU.

Sprint 2 implementation.
"""

from __future__ import annotations

import numpy as np
import pytest
import torch

from src.models.lstm_model import LSTMTrafficModel, evaluate_lstm, train_lstm


def _fake_data(n: int = 64, seq_len: int = 8, n_features: int = 5) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed=0)
    x = rng.standard_normal((n, seq_len, n_features)).astype(np.float32)
    y = (x.sum(axis=(1, 2)) * 0.1 + rng.standard_normal(n) * 0.01).astype(np.float32)
    return x, y


class TestLSTMTrafficModel:
    def test_forward_output_shape(self) -> None:
        model = LSTMTrafficModel(input_size=5, hidden_size=16, num_layers=1, dropout=0.0)
        x = torch.randn(4, 8, 5)
        out = model(x)
        assert out.shape == (4,)

    def test_forward_single_sample(self) -> None:
        model = LSTMTrafficModel(input_size=3, hidden_size=8, num_layers=1, dropout=0.0)
        x = torch.randn(1, 12, 3)
        out = model(x)
        assert out.shape == (1,)

    def test_forward_gradients_flow(self) -> None:
        model = LSTMTrafficModel(input_size=3, hidden_size=8, num_layers=1, dropout=0.0)
        x = torch.randn(2, 4, 3, requires_grad=False)
        y = torch.randn(2)
        pred = model(x)
        loss = ((pred - y) ** 2).mean()
        loss.backward()
        has_grad = any(
            p.grad is not None and p.grad.abs().sum().item() > 0 for p in model.parameters()
        )
        assert has_grad

    def test_multilayer_dropout_applied(self) -> None:
        # num_layers > 1 should not raise with dropout
        model = LSTMTrafficModel(input_size=3, hidden_size=8, num_layers=2, dropout=0.3)
        assert model.lstm.dropout == pytest.approx(0.3)


class TestTrainLSTM:
    def test_train_runs_and_loss_decreases(self) -> None:
        torch.manual_seed(0)
        x, y = _fake_data(n=128, seq_len=6, n_features=4)
        model = LSTMTrafficModel(input_size=4, hidden_size=16, num_layers=1, dropout=0.0)
        history = train_lstm(
            model,
            x,
            y,
            epochs=5,
            batch_size=16,
            learning_rate=1e-2,
            device=torch.device("cpu"),
        )
        assert len(history["train_losses"]) == 5
        assert history["train_losses"][-1] < history["train_losses"][0]

    def test_val_losses_recorded(self) -> None:
        x, y = _fake_data(n=64, seq_len=4, n_features=3)
        model = LSTMTrafficModel(input_size=3, hidden_size=8, num_layers=1, dropout=0.0)
        history = train_lstm(
            model,
            x[:48],
            y[:48],
            x_val=x[48:],
            y_val=y[48:],
            epochs=2,
            batch_size=8,
            learning_rate=1e-2,
            device=torch.device("cpu"),
        )
        assert len(history["val_losses"]) == 2
        assert all(not np.isnan(v) for v in history["val_losses"])


class TestEvaluateLSTM:
    def test_metrics_keys(self) -> None:
        x, y = _fake_data(n=64, seq_len=4, n_features=3)
        model = LSTMTrafficModel(input_size=3, hidden_size=8, num_layers=1, dropout=0.0)
        train_lstm(
            model, x, y, epochs=2, batch_size=16, learning_rate=1e-2, device=torch.device("cpu")
        )
        metrics = evaluate_lstm(model, x, y, device=torch.device("cpu"))
        assert set(metrics.keys()) == {"mae", "rmse", "r2"}
        assert metrics["mae"] >= 0
        assert metrics["rmse"] >= 0
