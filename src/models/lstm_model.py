"""LSTM model for sequential traffic flow prediction.

PyTorch-based LSTM network that captures temporal dependencies across
the configured sequence length and forecasts a single scalar flow value
one ``FORECAST_HORIZON`` ahead.

Sprint 2 implementation.
"""

from __future__ import annotations

import numpy as np
import torch
from loguru import logger
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from src.utils.config import LSTM_PARAMS


class LSTMTrafficModel(nn.Module):
    """Stacked LSTM followed by a linear head predicting a single scalar.

    Attributes:
        input_size: Number of features per timestep.
        hidden_size: Hidden-state dimension of the LSTM cells.
        num_layers: Depth of the stacked LSTM.
        dropout: Inter-layer dropout (ignored when ``num_layers == 1``).
    """

    def __init__(
        self,
        input_size: int,
        hidden_size: int = LSTM_PARAMS["hidden_size"],
        num_layers: int = LSTM_PARAMS["num_layers"],
        dropout: float = LSTM_PARAMS["dropout"],
    ) -> None:
        super().__init__()
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout

        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.head = nn.Linear(hidden_size, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Run one forward pass.

        Args:
            x: Input tensor of shape ``(batch, sequence_length,
                input_size)``.

        Returns:
            Tensor of shape ``(batch,)`` with the predicted target.
        """
        out, _ = self.lstm(x)
        last = out[:, -1, :]  # final timestep of every sequence
        y = self.head(last)
        return y.squeeze(-1)


def _choose_device(prefer_gpu: bool = True) -> torch.device:
    if prefer_gpu and torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def train_lstm(
    model: LSTMTrafficModel,
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_val: np.ndarray | None = None,
    y_val: np.ndarray | None = None,
    epochs: int = LSTM_PARAMS["epochs"],
    batch_size: int = LSTM_PARAMS["batch_size"],
    learning_rate: float = LSTM_PARAMS["learning_rate"],
    device: torch.device | None = None,
    epoch_callback=None,
) -> dict:
    """Fit an :class:`LSTMTrafficModel` with Adam + MSE.

    Args:
        model: The model to train (modified in place).
        x_train: Shape ``(n, seq_len, input_size)`` features.
        y_train: Shape ``(n,)`` targets.
        x_val: Optional validation features (same layout as ``x_train``).
        y_val: Optional validation targets.
        epochs: Training epochs.
        batch_size: Mini-batch size.
        learning_rate: Adam learning rate.
        device: Torch device; auto-detected when ``None``.
        epoch_callback: Optional ``callable(epoch, train_loss,
            val_loss)`` invoked after every epoch (e.g. for ClearML
            scalar logging).

    Returns:
        Dict with ``train_losses`` and ``val_losses`` lists.
    """
    device = device if device is not None else _choose_device()
    model = model.to(device)
    logger.info("Training LSTM on {} — {} epochs, batch_size={}", device, epochs, batch_size)

    x_tensor = torch.from_numpy(np.ascontiguousarray(x_train)).float()
    y_tensor = torch.from_numpy(np.ascontiguousarray(y_train)).float()
    loader = DataLoader(
        TensorDataset(x_tensor, y_tensor),
        batch_size=batch_size,
        shuffle=False,  # time-series: never shuffle across epochs either
    )

    have_val = x_val is not None and y_val is not None
    if have_val:
        x_val_t = torch.from_numpy(np.ascontiguousarray(x_val)).float().to(device)
        y_val_t = torch.from_numpy(np.ascontiguousarray(y_val)).float().to(device)

    opt = torch.optim.Adam(model.parameters(), lr=learning_rate)
    loss_fn = nn.MSELoss()

    train_losses: list[float] = []
    val_losses: list[float] = []

    for epoch in range(1, epochs + 1):
        model.train()
        epoch_loss = 0.0
        n_batches = 0
        for xb, yb in loader:
            xb, yb = xb.to(device), yb.to(device)
            opt.zero_grad()
            pred = model(xb)
            loss = loss_fn(pred, yb)
            loss.backward()
            opt.step()
            epoch_loss += loss.item()
            n_batches += 1
        avg_train = epoch_loss / max(n_batches, 1)
        train_losses.append(avg_train)

        avg_val = float("nan")
        if have_val:
            model.eval()
            with torch.no_grad():
                val_pred = model(x_val_t)
                avg_val = float(loss_fn(val_pred, y_val_t).item())
            val_losses.append(avg_val)

        if epoch == 1 or epoch % 5 == 0 or epoch == epochs:
            logger.info(
                "epoch {:>3}/{}  train_mse={:.4f}  val_mse={:.4f}",
                epoch,
                epochs,
                avg_train,
                avg_val,
            )
        if epoch_callback is not None:
            epoch_callback(epoch, avg_train, avg_val)

    return {"train_losses": train_losses, "val_losses": val_losses}


@torch.no_grad()
def evaluate_lstm(
    model: LSTMTrafficModel,
    x_test: np.ndarray,
    y_test: np.ndarray,
    device: torch.device | None = None,
) -> dict[str, float]:
    """Evaluate a trained LSTM on the test set.

    Args:
        model: Trained :class:`LSTMTrafficModel`.
        x_test: Feature tensor.
        y_test: Ground-truth targets.
        device: Torch device; auto-detected when ``None``.

    Returns:
        Dict with keys ``mae``, ``rmse``, ``r2``.
    """
    device = device if device is not None else _choose_device()
    model = model.to(device).eval()
    x_t = torch.from_numpy(np.ascontiguousarray(x_test)).float().to(device)
    preds = model(x_t).cpu().numpy()
    mae = float(mean_absolute_error(y_test, preds))
    rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
    r2 = float(r2_score(y_test, preds))
    logger.info("LSTM test — MAE={:.4f}  RMSE={:.4f}  R2={:.4f}", mae, rmse, r2)
    return {"mae": mae, "rmse": rmse, "r2": r2}
