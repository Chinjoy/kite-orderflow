# Kite Institutional Orderflow & SMC Terminal

An institutional-grade, real-time **Options & Futures Orderflow Analysis Terminal** for Indian equity derivatives (**NIFTY 50**, **BANKNIFTY**, and **SENSEX**), powered by the **Zerodha Kite Connect WebSocket API** and **TradingView Lightweight Charts (v4.1.1)**.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)
![KiteConnect](https://img.shields.io/badge/Zerodha-KiteConnect%20v4-orange)
![LightweightCharts](https://img.shields.io/badge/TradingView-Lightweight%20Charts%204.1.1-green)
![Flask](https://img.shields.io/badge/Flask-REST%20API-lightgrey?logo=flask)
![License](https://img.shields.io/badge/License-MIT-purple)

---

## 📸 Terminal Preview

![Kite Institutional Orderflow Terminal](assets/terminal_overview.png)

*Complete Live Terminal Interface: Dual-Column 6-chart split grid tracking Spot Smart Money Concepts (OB/FVG), Options CVD, ATM ±3 Options OI, Futures Orderflow Absorptions, and the docked Institutional Options Capital Dashboard in ₹ Crores.*

---

## 🌟 Key Features

### 1. Real-Time Aggressor Inference (Lee-Ready Algorithm)
- Evaluates Level 2 market depth and tick trade prices to infer **Aggressive Buyers** (hitting the Ask) vs. **Aggressive Sellers** (dumping at the Bid).
- Computes tick-by-tick Delta Volume and aggregates into synchronized candlestick bars (1M, 5M, 15M, 1H, 4H).

### 2. Dual-Column Institutional Split Terminal

![Dual Column Charts](assets/charts_dual_column.png)

- **Left Column (Spot & Dynamic Options Flow)**:
  - **Spot Candlestick Chart**: Multi-timeframe SMC Order Blocks & Fair Value Gaps (5M, 15M, 1H, 4H), swing pivots, and institutional iceberg markers.
  - **Combined Options CVD Chart**: CE Buy CVD (Electric Green), PE Buy CVD (Electric Magenta), CE Sell CVD / Resistance (Laser Red), PE Sell CVD / Support (Electric Cyan), and Net Options CVD (Gold).
  - **Dynamic ATM $\pm 3$ Options OI Change**: Bar-by-bar OI additions and unwinding in standardized **Lots** with 4-quadrant regime classification (`[Long Buildup]`, `[Short Buildup]`, `[Long Unwinding]`, `[Short Covering]`).
- **Right Column (Futures Orderflow & OI)**:
  - **Futures Candlestick Chart**: Direct orderflow patterns: `🧊 ABS` (Absorptions), `EXH` (Exhaustions), `DIV` (CVD Divergences), and `⚡ +OI` (Rapid OI surges $\ge 2.0\sigma$).
  - **Futures CVD Chart**: Net Futures CVD, Buy CVD, Sell CVD, and bar delta with 3x SMA neon glow.
  - **Futures OI Change**: Bar-by-bar Open Interest expansion/liquidation in standardized lots with cumulative OI trend.

### 3. Institutional Options & Futures Capital Dashboards (in ₹ Crores)

![Institutional Options and Futures Capital Dashboards](assets/orderflow_dashboard.png)

- Docked permanently beneath the 6-chart grid for both **Options** and **Futures** macro situational awareness:
- **Options Capital Dashboard**:
  - **Left Card (Active / Hovered Candle Flow)**: Dynamically binds to the crosshair hover timestamp across any of the 6 charts (and auto-reverts to `LIVE HH:MM` on mouse exit). Displays Call Buy vs Sell (₹ Cr), Put Buy vs Sell (₹ Cr), split ratio bars, Net Directional Flow ($[CE_{Buy} + PE_{Sell}] - [CE_{Sell} + PE_{Buy}]$ in ₹ Cr with Bullish %), and exchange SPAN writing margin deployed.
  - **Right Card (Session Cumulative Context - Today)**: Aggregates full-day institutional options turnover in **₹ Crores**, total writing margin committed, Day Net Force, and overall sentiment badge.
- **Futures Capital Dashboard (Below Options)**:
  - **Left Card (Active / Hovered Candle Futures Flow)**: Displays aggressive Futures Buy (Ask) vs Sell (Bid) turnover in ₹ Cr & Lots, split ratio bar, candle Net Delta & OI Δ, 4-quadrant regime badge (`Long Buildup`, `Short Covering`, etc.), Candle Net Flow in ₹ Cr, and SPAN Margin deployed.
  - **Right Card (Futures Session Cumulative Context - Today)**: Displays full-day aggressive Futures Buy vs Sell turnover in ₹ Cr & Lots, Day Net CVD & Day OI Δ, Day Net Flow (Bull % / Bear %), total SPAN Margin deployed, and session directional bias badge.

### 4. High-Performance Vectorized Architecture ($\le 50\text{ms}$ Latency)
- Vectorized array processing completely eliminates slow Pandas row iterations.
- Dedicated asynchronous worker continuously drains WebSocket ticks and pre-computes frames in memory.
- Instant sub-50ms JSON responses prevent browser freeze and request queuing.
- Lockstep 6-chart crosshair and logical range drag/pan synchronization.

---

## 🏛️ Architecture Overview

```
                      ┌────────────────────────────┐
                      │    Zerodha Kite Server     │
                      │  (KiteTicker WebSocket)   │
                      └─────────────┬──────────────┘
                                    │ Real-time ticks (Spot, FUT, ATM +-10 Options)
                                    ▼
                      ┌────────────────────────────┐
                      │      data_fetcher.py       │
                      │  • Lee-Ready Aggressor     │
                      │  • 5-Level Depth Flatten   │
                      │  • Batch CSV Archiver      │
                      └──────┬──────────────┬──────┘
       Flushes to CSV files  │              │ Broadcasts on ws://localhost:8765
                             ▼              ▼
                     ┌──────────────┐┌────────────────────────────┐
                     │ data/{index} ││     backend_server.py      │
                     │  Tick Files  ││  • Vectorized Resampling   │
                     └──────┬───────┘│  • Sub-50ms JSON Cache     │
                            │        │  • SMC & OF Math Engine    │
                            └───────►│  • Flask REST API (:8050)  │
                                     └─────────────┬──────────────┘
                                                   │ Serves Web App & API
                                                   ▼
                                     ┌────────────────────────────┐
                                     │  TradingView Dual Terminal │
                                     │   (templates/index.html)   │
                                     │   (static/app.js)          │
                                     └────────────────────────────┘
```

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- Python 3.10 or higher.
- An active Zerodha Kite Connect account (Developer App with API Key and API Secret from [developers.kite.trade](https://developers.kite.trade/)).

### 2. Installation
Clone this repository and install dependencies:
```bash
git clone https://github.com/pradeepji09-beep/kite-orderflow.git
cd kite-orderflow
pip install -r requirements.txt
```

### 3. Configuration
Open `config.py` and set your Kite API credentials:
```python
# config.py
KITE_API_KEY = "your_kite_api_key_here"
KITE_API_SECRET = "your_kite_api_secret_here"

# (Optional) For automated zero-click login via TOTP:
KITE_USER_ID = "your_user_id"
KITE_PASSWORD = "your_password"
KITE_TOTP_SECRET = "your_base32_totp_secret"  # from your authenticator setup
```
*(Tip: You can also set these via environment variables).*

### 4. Generate Daily Access Token
Zerodha Kite requires a fresh access token each trading day. Run:
```bash
python update_token.py
```
- **Automated Mode**: If you filled in `KITE_USER_ID`, `KITE_PASSWORD`, and `KITE_TOTP_SECRET`, it logs in headlessly, generates the access token, and saves it to `access_token.txt` in ~2 seconds.
- **Manual Web Mode**: If credentials are not provided, it prints the Kite login URL. Open it in your browser, log in, copy the redirected URL or `request_token`, and paste it into the console.

### 5. Launch the Terminal
#### On Windows:
Double-click `start_terminal.bat` (or run it from PowerShell/CMD).

#### On Linux / macOS / Manual Command Line:
Open two terminal tabs:
```bash
# Terminal 1: Start Real-Time Tick Streamer
python data_fetcher.py

# Terminal 2: Start Flask Backend Server
python backend_server.py
```
Open your browser at **`http://localhost:8050`**.

---

## 📂 Project Structure

```
kite_orderflow/
├── config.py                 # Central configuration (API keys, ports, paths)
├── update_token.py           # Automated or interactive Kite token updater
├── data_fetcher.py           # WebSocket tick streamer & orderflow processor
├── backend_server.py         # Flask REST API & TradingView charting engine
├── smc_orderflow_indicators.py # Pure-python SMC & orderflow indicator formulas
├── requirements.txt          # Python package dependencies
├── .gitignore                # Excludes tokens, data, cache, and logs
├── start_terminal.bat        # Windows one-click startup script
├── stop_terminal.bat         # One-click process shutdown script
├── README.md                 # Project documentation
├── templates/
│   └── index.html            # TradingView Dual-Column Split Terminal UI
└── static/
    └── app.js                # Frontend client logic & chart synchronization
```

---

## 📊 Understanding the Orderflow Dashboard

### 1. Buying vs. Selling Asymmetry
In options trading:
- **Option Buyers** commit only premium outlay ($\text{Lots} \times \text{LotSize} \times \text{LTP}$).
- **Option Writers (Sellers)** must commit exchange **SPAN + Exposure Margin** (~₹1.30L/lot for NIFTY, ~₹1.40L for BANKNIFTY, ~₹1.20L for SENSEX).

The dashboard displays both actual cash outlay (Buying) and institutional margin deployed (Selling) strictly in **₹ Crores** ($₹1\text{ Cr} = 10,000,000$).

### 2. Net Directional Flow Formula
$$\text{Bullish Force} = CE_{\text{Buy Outlay}} + PE_{\text{Sell Outlay}}$$
$$\text{Bearish Force} = PE_{\text{Buy Outlay}} + CE_{\text{Sell Outlay}}$$
$$\mathbf{\text{Candle Net Flow}} = \mathbf{\text{Bullish Force}} - \mathbf{\text{Bearish Force}} \quad (\text{₹ Crores})$$

- **Positive (Green)**: Call buyers and put writers overpowered the market $\to$ Upward institutional pressure.
- **Negative (Red)**: Put buyers and call writers dominated $\to$ Downward institutional pressure.

---

## 🔒 Security & Best Practices
- **Never commit `access_token.txt` or `.env` files to GitHub**. The `.gitignore` file is pre-configured to block them.
- Keep your `KITE_API_SECRET` and `KITE_PASSWORD` strictly confidential.
- The terminal runs locally on your machine on `http://localhost:8050`.

---

## ⚠️ Disclaimer
This software is developed for **educational and research purposes only**. Trading in derivative financial instruments carries substantial risk of loss. The authors assume no responsibility or liability for any trading decisions or monetary losses incurred. Always practice prudent risk management and consult a registered financial advisor before executing live trades.

