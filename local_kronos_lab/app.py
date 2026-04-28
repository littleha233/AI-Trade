from __future__ import annotations

import argparse
import hmac
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from flask import Flask, Response, jsonify, render_template, request


ROOT = Path(__file__).resolve().parents[1]
KRONOS_ROOT = ROOT / "Kronos"
if str(KRONOS_ROOT) not in sys.path:
    sys.path.insert(0, str(KRONOS_ROOT))

from model import Kronos, KronosPredictor, KronosTokenizer  # noqa: E402


BITGET_CANDLES_URL = "https://api.bitget.com/api/v2/spot/market/candles"

MODEL_CONFIGS = {
    "kronos-mini": {
        "label": "Kronos-mini",
        "model_id": "NeoQuasar/Kronos-mini",
        "tokenizer_id": "NeoQuasar/Kronos-Tokenizer-2k",
        "context_length": 2048,
        "params": "4.1M",
        "description": "更轻量，适合快速探索和多币种轮询。",
    },
    "kronos-small": {
        "label": "Kronos-small",
        "model_id": "NeoQuasar/Kronos-small",
        "tokenizer_id": "NeoQuasar/Kronos-Tokenizer-base",
        "context_length": 512,
        "params": "24.7M",
        "description": "默认推荐，速度和质量比较均衡。",
    },
    "kronos-base": {
        "label": "Kronos-base",
        "model_id": "NeoQuasar/Kronos-base",
        "tokenizer_id": "NeoQuasar/Kronos-Tokenizer-base",
        "context_length": 512,
        "params": "102.3M",
        "description": "更重，适合你确认场景后再做深入研究。",
    },
}

GRANULARITY_OPTIONS = {
    "5min": {"label": "5 分钟", "default_horizon": 36},
    "15min": {"label": "15 分钟", "default_horizon": 32},
    "30min": {"label": "30 分钟", "default_horizon": 24},
    "1h": {"label": "1 小时", "default_horizon": 24},
    "4h": {"label": "4 小时", "default_horizon": 18},
    "1day": {"label": "1 天", "default_horizon": 10},
}

INDICATOR_OPTIONS = {
    "ema20": "EMA 20",
    "ema50": "EMA 50",
    "sma20": "SMA 20",
    "bollinger": "Bollinger",
    "rsi": "RSI 14",
    "macd": "MACD",
    "atr": "ATR 14",
    "volume_ma20": "Volume MA 20",
}

FOCUS_OPTIONS = {
    "trend": "趋势跟随",
    "breakout": "突破确认",
    "mean_reversion": "均值回归",
    "risk": "风险优先",
}


app = Flask(__name__, template_folder="templates", static_folder="static")
_PREDICTOR_CACHE: dict[str, KronosPredictor] = {}


def auth_enabled() -> bool:
    return bool(os.getenv("KRONOS_LAB_USERNAME") and os.getenv("KRONOS_LAB_PASSWORD"))


def check_basic_auth() -> bool:
    auth = request.authorization
    expected_user = os.getenv("KRONOS_LAB_USERNAME", "")
    expected_password = os.getenv("KRONOS_LAB_PASSWORD", "")
    if not auth:
        return False
    return hmac.compare_digest(auth.username or "", expected_user) and hmac.compare_digest(
        auth.password or "",
        expected_password,
    )


@app.before_request
def require_basic_auth():
    if request.path == "/healthz" or not auth_enabled():
        return None
    if check_basic_auth():
        return None
    return Response(
        "Authentication required",
        401,
        {"WWW-Authenticate": 'Basic realm="Kronos Crypto Research Lab"'},
    )


def safe_float(value: float | int | np.floating | None) -> float | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(numeric) or math.isinf(numeric):
        return None
    return numeric


def predictor_for(model_name: str) -> KronosPredictor:
    if model_name not in MODEL_CONFIGS:
        raise ValueError(f"Unsupported model: {model_name}")
    if model_name not in _PREDICTOR_CACHE:
        config = MODEL_CONFIGS[model_name]
        tokenizer = KronosTokenizer.from_pretrained(config["tokenizer_id"])
        model = Kronos.from_pretrained(config["model_id"])
        _PREDICTOR_CACHE[model_name] = KronosPredictor(
            model=model,
            tokenizer=tokenizer,
            max_context=config["context_length"],
        )
    return _PREDICTOR_CACHE[model_name]


def fetch_market_data(symbol: str, granularity: str, bars: int) -> pd.DataFrame:
    params = {"symbol": symbol.upper(), "granularity": granularity, "limit": min(max(bars, 120), 1000)}
    response = requests.get(BITGET_CANDLES_URL, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("data", [])
    if not rows:
        raise ValueError("交易所未返回 K 线数据。")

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
    for column in ["open", "high", "low", "close", "volume", "usdt_volume"]:
        df[column] = pd.to_numeric(df[column], errors="raise")
    df = df.sort_values("timestamps").reset_index(drop=True)
    df["amount"] = df["usdt_volume"]
    return df[["timestamps", "open", "high", "low", "close", "volume", "amount"]]


def infer_step_delta(timestamps: pd.Series) -> pd.Timedelta:
    diffs = timestamps.diff().dropna()
    if diffs.empty:
        return pd.Timedelta(hours=1)
    return diffs.mode().iloc[0]


def build_future_timestamps(last_timestamp: pd.Timestamp, delta: pd.Timedelta, periods: int) -> pd.Series:
    return pd.Series(pd.date_range(start=last_timestamp + delta, periods=periods, freq=delta))


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    enriched = df.copy()
    close = enriched["close"]
    high = enriched["high"]
    low = enriched["low"]
    volume = enriched["volume"]

    enriched["ema20"] = close.ewm(span=20, adjust=False).mean()
    enriched["ema50"] = close.ewm(span=50, adjust=False).mean()
    enriched["sma20"] = close.rolling(window=20).mean()

    rolling_std = close.rolling(window=20).std()
    enriched["bollinger_upper"] = enriched["sma20"] + 2 * rolling_std
    enriched["bollinger_lower"] = enriched["sma20"] - 2 * rolling_std

    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = loss.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    enriched["rsi"] = 100 - (100 / (1 + rs))

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    enriched["macd"] = ema12 - ema26
    enriched["macd_signal"] = enriched["macd"].ewm(span=9, adjust=False).mean()
    enriched["macd_hist"] = enriched["macd"] - enriched["macd_signal"]

    prev_close = close.shift(1)
    tr_components = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    )
    enriched["atr"] = tr_components.max(axis=1).rolling(window=14).mean()
    enriched["volume_ma20"] = volume.rolling(window=20).mean()
    return enriched


def signal_bias(change_pct: float) -> str:
    if change_pct >= 1.5:
        return "偏强上行"
    if change_pct >= 0.4:
        return "温和看多"
    if change_pct <= -1.5:
        return "偏弱下行"
    if change_pct <= -0.4:
        return "温和看空"
    return "区间震荡"


def summarize_analysis(
    history_df: pd.DataFrame,
    pred_df: pd.DataFrame,
    combined_df: pd.DataFrame,
    focus_mode: str,
    user_note: str,
) -> dict:
    latest_hist = history_df.iloc[-1]
    latest_pred = pred_df.iloc[-1]
    predicted_change_pct = (latest_pred["close"] / latest_hist["close"] - 1.0) * 100.0
    predicted_high = float(pred_df["high"].max())
    predicted_low = float(pred_df["low"].min())
    predicted_close_mean = float(pred_df["close"].mean())

    recent = combined_df.tail(max(len(pred_df), 60))
    last_rsi = safe_float(recent["rsi"].iloc[-1])
    last_macd_hist = safe_float(recent["macd_hist"].iloc[-1])
    last_atr = safe_float(recent["atr"].iloc[-1])
    last_ema20 = safe_float(recent["ema20"].iloc[-1])
    last_ema50 = safe_float(recent["ema50"].iloc[-1])
    latest_close = float(latest_hist["close"])

    trend_alignment = "多头排列" if last_ema20 and last_ema50 and last_ema20 > last_ema50 else "均线未形成明显多头"
    volatility_ratio = ((last_atr / latest_close) * 100.0) if last_atr else None

    insights: list[str] = []
    if focus_mode == "trend":
        insights.append(f"模型给出的 1 个预测窗口末端偏向 {signal_bias(predicted_change_pct)}，预计涨跌幅约 {predicted_change_pct:.2f}%。")
        insights.append(f"均线状态目前为 {trend_alignment}，更适合观察顺势延续，而不是逆势抄底。")
    elif focus_mode == "breakout":
        insights.append(f"预测区间高点约在 {predicted_high:,.2f}，低点约在 {predicted_low:,.2f}，适合拿来盯关键突破区。")
        insights.append(f"如果后续收盘持续站上近期预测高位，突破交易会比中途追单更稳。")
    elif focus_mode == "mean_reversion":
        insights.append(f"预测均值价格约为 {predicted_close_mean:,.2f}，可把它当成接下来一个窗口的回归中轴。")
        insights.append("这类模式更适合结合 RSI 和布林带边缘，不建议单独凭模型方向做反转。")
    else:
        insights.append(f"当前预测偏向 {signal_bias(predicted_change_pct)}，但更值得注意的是未来波动区间大致在 {predicted_low:,.2f} 到 {predicted_high:,.2f}。")
        insights.append("如果你准备用于交易执行，先根据预测区间反推止损和单笔风险，再考虑方向。")

    if last_rsi is not None:
        if last_rsi >= 70:
            insights.append(f"RSI 约为 {last_rsi:.1f}，已经接近过热区，更适合防追高而不是盲目加仓。")
        elif last_rsi <= 30:
            insights.append(f"RSI 约为 {last_rsi:.1f}，处在偏弱区域，若做反弹需要等待确认。")
        else:
            insights.append(f"RSI 约为 {last_rsi:.1f}，动能处在中性偏强区。")

    if last_macd_hist is not None:
        if last_macd_hist > 0:
            insights.append("MACD 柱体为正，短线动能还在多头一侧。")
        elif last_macd_hist < 0:
            insights.append("MACD 柱体为负，说明短线修复之前仍要防回撤。")

    if volatility_ratio is not None:
        insights.append(f"ATR / 现价约为 {volatility_ratio:.2f}%，这是你设置止损和仓位时最该参考的风险尺度。")

    if user_note.strip():
        insights.append(f"你在页面里填写的关注点是“{user_note.strip()}”，我会建议你把它当成这次结果的主判断条件。")

    metrics = {
        "current_close": latest_close,
        "predicted_close": float(latest_pred["close"]),
        "predicted_change_pct": predicted_change_pct,
        "predicted_high": predicted_high,
        "predicted_low": predicted_low,
        "forecast_bias": signal_bias(predicted_change_pct),
        "latest_rsi": last_rsi,
        "latest_atr": last_atr,
        "trend_alignment": trend_alignment,
    }
    return {"metrics": metrics, "insights": insights}


def serialize_records(df: pd.DataFrame) -> list[dict]:
    records: list[dict] = []
    for _, row in df.iterrows():
        record = {}
        for key, value in row.items():
            if isinstance(value, pd.Timestamp):
                record[key] = value.isoformat()
            else:
                record[key] = safe_float(value) if isinstance(value, (float, int, np.floating)) else value
        records.append(record)
    return records


@app.get("/")
def index():
    return render_template(
        "index.html",
        model_configs=MODEL_CONFIGS,
        granularity_options=GRANULARITY_OPTIONS,
        indicator_options=INDICATOR_OPTIONS,
        focus_options=FOCUS_OPTIONS,
    )


@app.get("/healthz")
def healthz():
    return jsonify({"ok": True, "service": "kronos-crypto-research-lab"})


@app.get("/api/config")
def api_config():
    return jsonify(
        {
            "models": MODEL_CONFIGS,
            "granularityOptions": GRANULARITY_OPTIONS,
            "indicatorOptions": INDICATOR_OPTIONS,
            "focusOptions": FOCUS_OPTIONS,
            "defaults": {
                "symbol": "BTCUSDT",
                "granularity": "1h",
                "lookback": 400,
                "pred_len": 24,
                "model_name": "kronos-small",
                "temperature": 1.0,
                "top_p": 0.9,
                "sample_count": 3,
                "indicators": ["ema20", "ema50", "bollinger", "rsi", "macd", "atr"],
                "focus_mode": "trend",
            },
        }
    )


@app.post("/api/analyze")
def api_analyze():
    payload = request.get_json(force=True)

    symbol = str(payload.get("symbol", "BTCUSDT")).upper().strip()
    granularity = str(payload.get("granularity", "1h")).strip()
    model_name = str(payload.get("model_name", "kronos-small")).strip()
    lookback = int(payload.get("lookback", 400))
    pred_len = int(payload.get("pred_len", 24))
    temperature = float(payload.get("temperature", 1.0))
    top_p = float(payload.get("top_p", 0.9))
    sample_count = int(payload.get("sample_count", 3))
    focus_mode = str(payload.get("focus_mode", "trend")).strip()
    selected_indicators = payload.get("indicators", [])
    user_note = str(payload.get("user_note", "")).strip()

    if granularity not in GRANULARITY_OPTIONS:
        return jsonify({"error": f"Unsupported granularity: {granularity}"}), 400
    if model_name not in MODEL_CONFIGS:
        return jsonify({"error": f"Unsupported model: {model_name}"}), 400
    if focus_mode not in FOCUS_OPTIONS:
        return jsonify({"error": f"Unsupported focus mode: {focus_mode}"}), 400

    lookback = max(64, min(lookback, MODEL_CONFIGS[model_name]["context_length"]))
    pred_len = max(4, min(pred_len, 72))
    sample_count = max(1, min(sample_count, 8))
    top_p = max(0.1, min(top_p, 0.99))
    temperature = max(0.2, min(temperature, 1.8))

    try:
        raw_df = fetch_market_data(symbol=symbol, granularity=granularity, bars=lookback + pred_len + 24)
        history_df = raw_df.tail(lookback).reset_index(drop=True)
        step_delta = infer_step_delta(history_df["timestamps"])
        future_timestamps = build_future_timestamps(history_df["timestamps"].iloc[-1], step_delta, pred_len)

        predictor = predictor_for(model_name)
        pred_df = predictor.predict(
            df=history_df[["open", "high", "low", "close", "volume", "amount"]],
            x_timestamp=history_df["timestamps"],
            y_timestamp=future_timestamps,
            pred_len=pred_len,
            T=temperature,
            top_p=top_p,
            sample_count=sample_count,
            verbose=False,
        ).reset_index().rename(columns={"index": "timestamps"})

        history_labeled = history_df.copy()
        history_labeled["segment"] = "history"
        pred_labeled = pred_df.copy()
        pred_labeled["segment"] = "prediction"

        combined = pd.concat([history_labeled, pred_labeled], ignore_index=True)
        combined = compute_indicators(combined)

        analysis = summarize_analysis(history_df=history_df, pred_df=pred_df, combined_df=combined, focus_mode=focus_mode, user_note=user_note)
        return jsonify(
            {
                "meta": {
                    "symbol": symbol,
                    "granularity": granularity,
                    "model_name": model_name,
                    "lookback": lookback,
                    "pred_len": pred_len,
                    "temperature": temperature,
                    "top_p": top_p,
                    "sample_count": sample_count,
                    "focus_mode": focus_mode,
                    "model_context_length": MODEL_CONFIGS[model_name]["context_length"],
                    "last_history_timestamp": history_df["timestamps"].iloc[-1].isoformat(),
                },
                "selectedIndicators": selected_indicators,
                "metrics": analysis["metrics"],
                "insights": analysis["insights"],
                "records": serialize_records(combined),
                "forecastPreview": serialize_records(pred_df.head(8)),
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Kronos crypto research lab.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
