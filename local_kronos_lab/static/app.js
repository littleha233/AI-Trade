const form = document.getElementById("analysis-form");
const statusBox = document.getElementById("status-box");
const submitBtn = document.getElementById("submit-btn");
const resetBtn = document.getElementById("reset-btn");
const metricsGrid = document.getElementById("metrics-grid");
const insightsList = document.getElementById("insights-list");
const metaLine = document.getElementById("meta-line");
const forecastTableBody = document.getElementById("forecast-table-body");

let defaults = null;

function setStatus(kind, text) {
    statusBox.className = `status-box status-${kind}`;
    statusBox.textContent = text;
}

function formatNumber(value, digits = 2) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return "N/A";
    }
    return Number(value).toLocaleString("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
    });
}

function formatPercent(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return "N/A";
    }
    const numeric = Number(value);
    const sign = numeric > 0 ? "+" : "";
    return `${sign}${numeric.toFixed(2)}%`;
}

function selectedIndicators() {
    return Array.from(document.querySelectorAll('input[name="indicators"]:checked')).map((node) => node.value);
}

function collectPayload() {
    return {
        symbol: document.getElementById("symbol").value.trim(),
        granularity: document.getElementById("granularity").value,
        model_name: document.getElementById("model_name").value,
        focus_mode: document.getElementById("focus_mode").value,
        lookback: Number(document.getElementById("lookback").value),
        pred_len: Number(document.getElementById("pred_len").value),
        temperature: Number(document.getElementById("temperature").value),
        top_p: Number(document.getElementById("top_p").value),
        sample_count: Number(document.getElementById("sample_count").value),
        user_note: document.getElementById("user_note").value.trim(),
        indicators: selectedIndicators(),
    };
}

function renderMetrics(metrics) {
    const cards = [
        {
            label: "Current Close",
            value: formatNumber(metrics.current_close),
            note: "最新历史收盘价",
        },
        {
            label: "Predicted Close",
            value: formatNumber(metrics.predicted_close),
            note: "预测窗口末端收盘价",
        },
        {
            label: "Predicted Change",
            value: formatPercent(metrics.predicted_change_pct),
            note: metrics.forecast_bias,
        },
        {
            label: "Forecast Range",
            value: `${formatNumber(metrics.predicted_low)} - ${formatNumber(metrics.predicted_high)}`,
            note: "预测区间低点 / 高点",
        },
        {
            label: "Latest RSI",
            value: formatNumber(metrics.latest_rsi),
            note: "动能冷热度",
        },
        {
            label: "Latest ATR",
            value: formatNumber(metrics.latest_atr),
            note: "波动尺度",
        },
        {
            label: "Trend Alignment",
            value: metrics.trend_alignment || "N/A",
            note: "均线结构",
        },
    ];

    metricsGrid.innerHTML = cards
        .map((card) => `
            <article class="metric-card">
                <span>${card.label}</span>
                <strong>${card.value}</strong>
                <em>${card.note}</em>
            </article>
        `)
        .join("");
}

function renderInsights(items) {
    if (!items || items.length === 0) {
        insightsList.innerHTML = "<li>暂无洞察输出。</li>";
        return;
    }
    insightsList.innerHTML = items.map((item) => `<li>${item}</li>`).join("");
}

function renderForecastTable(rows) {
    if (!rows || rows.length === 0) {
        forecastTableBody.innerHTML = '<tr><td colspan="6" class="empty-cell">暂无结果</td></tr>';
        return;
    }
    forecastTableBody.innerHTML = rows
        .map((row) => `
            <tr>
                <td>${new Date(row.timestamps).toLocaleString("sv-SE", { hour12: false })}</td>
                <td>${formatNumber(row.open)}</td>
                <td>${formatNumber(row.high)}</td>
                <td>${formatNumber(row.low)}</td>
                <td>${formatNumber(row.close)}</td>
                <td>${formatNumber(row.volume, 0)}</td>
            </tr>
        `)
        .join("");
}

function renderPriceChart(records, indicators) {
    const history = records.filter((row) => row.segment === "history");
    const prediction = records.filter((row) => row.segment === "prediction");

    const traces = [
        {
            type: "candlestick",
            x: history.map((row) => row.timestamps),
            open: history.map((row) => row.open),
            high: history.map((row) => row.high),
            low: history.map((row) => row.low),
            close: history.map((row) => row.close),
            name: "Historical",
            increasing: { line: { color: "#189c80" } },
            decreasing: { line: { color: "#d45b34" } },
        },
        {
            type: "candlestick",
            x: prediction.map((row) => row.timestamps),
            open: prediction.map((row) => row.open),
            high: prediction.map((row) => row.high),
            low: prediction.map((row) => row.low),
            close: prediction.map((row) => row.close),
            name: "Prediction",
            increasing: { line: { color: "#0d5a72" } },
            decreasing: { line: { color: "#b47d3c" } },
            opacity: 0.85,
        },
    ];

    if (indicators.includes("ema20")) {
        traces.push({
            type: "scatter",
            mode: "lines",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.ema20),
            name: "EMA20",
            line: { color: "#145f64", width: 2 },
        });
    }
    if (indicators.includes("ema50")) {
        traces.push({
            type: "scatter",
            mode: "lines",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.ema50),
            name: "EMA50",
            line: { color: "#8e5f2c", width: 2 },
        });
    }
    if (indicators.includes("sma20")) {
        traces.push({
            type: "scatter",
            mode: "lines",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.sma20),
            name: "SMA20",
            line: { color: "#6c7482", width: 1.5, dash: "dot" },
        });
    }
    if (indicators.includes("bollinger")) {
        traces.push(
            {
                type: "scatter",
                mode: "lines",
                x: records.map((row) => row.timestamps),
                y: records.map((row) => row.bollinger_upper),
                name: "Boll Upper",
                line: { color: "rgba(20, 95, 100, 0.25)", width: 1.5 },
            },
            {
                type: "scatter",
                mode: "lines",
                x: records.map((row) => row.timestamps),
                y: records.map((row) => row.bollinger_lower),
                name: "Boll Lower",
                line: { color: "rgba(20, 95, 100, 0.25)", width: 1.5 },
                fill: "tonexty",
                fillcolor: "rgba(20, 95, 100, 0.05)",
            }
        );
    }

    Plotly.newPlot(
        "price-chart",
        traces,
        {
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            margin: { l: 48, r: 24, t: 18, b: 42 },
            xaxis: { rangeslider: { visible: false }, gridcolor: "rgba(20, 95, 100, 0.07)" },
            yaxis: { gridcolor: "rgba(20, 95, 100, 0.07)" },
            legend: { orientation: "h", y: 1.12, x: 0 },
        },
        { responsive: true }
    );
}

function renderOscillatorChart(records, indicators) {
    const traces = [];
    if (indicators.includes("rsi")) {
        traces.push({
            type: "scatter",
            mode: "lines",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.rsi),
            name: "RSI14",
            line: { color: "#145f64", width: 2.2 },
        });
        traces.push(
            {
                type: "scatter",
                mode: "lines",
                x: [records[0]?.timestamps, records[records.length - 1]?.timestamps],
                y: [70, 70],
                name: "RSI 70",
                line: { color: "rgba(180, 58, 30, 0.4)", dash: "dash" },
            },
            {
                type: "scatter",
                mode: "lines",
                x: [records[0]?.timestamps, records[records.length - 1]?.timestamps],
                y: [30, 30],
                name: "RSI 30",
                line: { color: "rgba(21, 109, 80, 0.4)", dash: "dash" },
            }
        );
    }

    if (indicators.includes("macd")) {
        traces.push(
            {
                type: "scatter",
                mode: "lines",
                x: records.map((row) => row.timestamps),
                y: records.map((row) => row.macd),
                name: "MACD",
                line: { color: "#8e5f2c", width: 2 },
            },
            {
                type: "scatter",
                mode: "lines",
                x: records.map((row) => row.timestamps),
                y: records.map((row) => row.macd_signal),
                name: "Signal",
                line: { color: "#4f6470", width: 1.5 },
            },
            {
                type: "bar",
                x: records.map((row) => row.timestamps),
                y: records.map((row) => row.macd_hist),
                name: "Hist",
                marker: {
                    color: records.map((row) => (row.macd_hist >= 0 ? "rgba(20,95,100,0.35)" : "rgba(180,58,30,0.35)")),
                },
                opacity: 0.7,
            }
        );
    }

    Plotly.newPlot(
        "oscillator-chart",
        traces,
        {
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            margin: { l: 44, r: 24, t: 18, b: 40 },
            xaxis: { gridcolor: "rgba(20, 95, 100, 0.07)" },
            yaxis: { gridcolor: "rgba(20, 95, 100, 0.07)" },
            legend: { orientation: "h", y: 1.14, x: 0 },
        },
        { responsive: true }
    );
}

function renderRiskChart(records, indicators) {
    const traces = [
        {
            type: "bar",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.volume),
            name: "Volume",
            marker: { color: "rgba(20, 95, 100, 0.28)" },
        },
    ];

    if (indicators.includes("volume_ma20")) {
        traces.push({
            type: "scatter",
            mode: "lines",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.volume_ma20),
            name: "Vol MA20",
            yaxis: "y",
            line: { color: "#8e5f2c", width: 2 },
        });
    }

    if (indicators.includes("atr")) {
        traces.push({
            type: "scatter",
            mode: "lines",
            x: records.map((row) => row.timestamps),
            y: records.map((row) => row.atr),
            name: "ATR14",
            yaxis: "y2",
            line: { color: "#b43a1e", width: 2.2 },
        });
    }

    Plotly.newPlot(
        "risk-chart",
        traces,
        {
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            margin: { l: 44, r: 48, t: 18, b: 40 },
            xaxis: { gridcolor: "rgba(20, 95, 100, 0.07)" },
            yaxis: { title: "Volume", gridcolor: "rgba(20, 95, 100, 0.07)" },
            yaxis2: {
                title: "ATR",
                overlaying: "y",
                side: "right",
                showgrid: false,
            },
            legend: { orientation: "h", y: 1.14, x: 0 },
        },
        { responsive: true }
    );
}

async function runAnalysis() {
    const payload = collectPayload();
    setStatus("loading", "正在拉取行情并运行 Kronos 预测，这一步第一次会稍慢一些。");
    submitBtn.disabled = true;

    try {
        const response = await fetch("/api/analyze", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "分析失败");
        }

        metaLine.textContent = `${result.meta.symbol} · ${result.meta.granularity} · ${result.meta.model_name} · lookback ${result.meta.lookback} · forecast ${result.meta.pred_len} · sample ${result.meta.sample_count}`;
        renderMetrics(result.metrics);
        renderInsights(result.insights);
        renderForecastTable(result.forecastPreview);
        renderPriceChart(result.records, result.selectedIndicators);
        renderOscillatorChart(result.records, result.selectedIndicators);
        renderRiskChart(result.records, result.selectedIndicators);
        setStatus("success", "分析完成。建议先看预测区间和 ATR，再决定这是不是一笔值得继续研究的交易。");
    } catch (error) {
        setStatus("error", error.message || "分析失败，请稍后再试。");
    } finally {
        submitBtn.disabled = false;
    }
}

function applyDefaults() {
    if (!defaults) return;
    document.getElementById("symbol").value = defaults.symbol;
    document.getElementById("granularity").value = defaults.granularity;
    document.getElementById("model_name").value = defaults.model_name;
    document.getElementById("focus_mode").value = defaults.focus_mode;
    document.getElementById("lookback").value = defaults.lookback;
    document.getElementById("pred_len").value = defaults.pred_len;
    document.getElementById("temperature").value = defaults.temperature;
    document.getElementById("top_p").value = defaults.top_p;
    document.getElementById("sample_count").value = defaults.sample_count;
    document.getElementById("user_note").value = "";

    document.querySelectorAll('input[name="indicators"]').forEach((node) => {
        node.checked = defaults.indicators.includes(node.value);
    });
}

async function loadConfig() {
    const response = await fetch("/api/config");
    const config = await response.json();
    defaults = config.defaults;
    applyDefaults();
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    await runAnalysis();
});

resetBtn.addEventListener("click", () => {
    applyDefaults();
    setStatus("idle", "参数已恢复默认。你可以直接重新分析，或者修改你的研究要求。");
});

document.addEventListener("DOMContentLoaded", async () => {
    await loadConfig();
    await runAnalysis();
});
