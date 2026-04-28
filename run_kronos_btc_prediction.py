from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import requests


ROOT = Path(__file__).resolve().parent
KRONOS_ROOT = ROOT / "Kronos"
if str(KRONOS_ROOT) not in sys.path:
    sys.path.insert(0, str(KRONOS_ROOT))

from model import Kronos, KronosPredictor, KronosTokenizer  # noqa: E402


BITGET_CANDLES_URL = "https://api.bitget.com/api/v2/spot/market/candles"


def fetch_btcusdt_hourly(limit: int = 450) -> pd.DataFrame:
    params = {
        "symbol": "BTCUSDT",
        "granularity": "1h",
        "limit": limit,
    }
    response = requests.get(BITGET_CANDLES_URL, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    rows = payload["data"]

    df = pd.DataFrame(
        rows,
        columns=[
            "timestamp_ms",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "usdt_volume",
        ],
    )
    df["timestamps"] = pd.to_datetime(df["timestamp_ms"].astype("int64"), unit="ms", utc=True)
    for col in ["open", "high", "low", "close", "volume", "usdt_volume"]:
        df[col] = pd.to_numeric(df[col], errors="raise")
    df = df.sort_values("timestamps").reset_index(drop=True)
    df["amount"] = df["usdt_volume"]
    return df[["timestamps", "open", "high", "low", "close", "volume", "amount"]]


def infer_step_delta(ts: pd.Series) -> pd.Timedelta:
    diffs = ts.diff().dropna()
    if diffs.empty:
        return pd.Timedelta(hours=1)
    return diffs.mode().iloc[0]


def build_future_timestamps(last_ts: pd.Timestamp, delta: pd.Timedelta, pred_len: int) -> pd.Series:
    return pd.Series(pd.date_range(start=last_ts + delta, periods=pred_len, freq=delta))


def plot_prediction(history: pd.DataFrame, pred_df: pd.DataFrame, output_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(history["timestamps"], history["close"], label="Historical Close", color="#1f77b4", linewidth=1.5)
    ax.plot(pred_df.index, pred_df["close"], label="Predicted Close", color="#d62728", linewidth=1.8)
    ax.axvline(history["timestamps"].iloc[-1], color="#555555", linestyle="--", linewidth=1)
    ax.set_title("BTCUSDT 1H Forecast with Kronos")
    ax.set_xlabel("Timestamp (UTC)")
    ax.set_ylabel("Price")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)


def main() -> None:
    lookback = 400
    pred_len = 24
    output_dir = ROOT / "artifacts" / "kronos_btc_prediction"
    output_dir.mkdir(parents=True, exist_ok=True)

    df = fetch_btcusdt_hourly(limit=450)
    history = df.tail(lookback).reset_index(drop=True)
    delta = infer_step_delta(history["timestamps"])
    future_timestamps = build_future_timestamps(history["timestamps"].iloc[-1], delta, pred_len)

    tokenizer = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
    model = Kronos.from_pretrained("NeoQuasar/Kronos-small")
    predictor = KronosPredictor(model, tokenizer, max_context=512)

    pred_df = predictor.predict(
        df=history[["open", "high", "low", "close", "volume", "amount"]],
        x_timestamp=history["timestamps"],
        y_timestamp=future_timestamps,
        pred_len=pred_len,
        T=1.0,
        top_p=0.9,
        sample_count=3,
        verbose=False,
    )

    csv_path = output_dir / "btcusdt_1h_prediction.csv"
    json_path = output_dir / "btcusdt_1h_summary.json"
    png_path = output_dir / "btcusdt_1h_prediction.png"

    pred_df.to_csv(csv_path, index_label="timestamps")
    plot_prediction(history, pred_df, png_path)

    last_close = float(history["close"].iloc[-1])
    last_pred_close = float(pred_df["close"].iloc[-1])
    summary = {
        "generated_at_utc": pd.Timestamp.utcnow().isoformat(),
        "last_history_timestamp_utc": history["timestamps"].iloc[-1].isoformat(),
        "forecast_horizon_hours": pred_len,
        "last_history_close": last_close,
        "first_prediction_close": float(pred_df["close"].iloc[0]),
        "last_prediction_close": last_pred_close,
        "predicted_change_pct": (last_pred_close / last_close - 1.0) * 100.0,
        "prediction_csv": str(csv_path),
        "prediction_png": str(png_path),
    }
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("\nPrediction head:")
    print(pred_df.head().to_string())
    print("\nPrediction tail:")
    print(pred_df.tail().to_string())


if __name__ == "__main__":
    main()
