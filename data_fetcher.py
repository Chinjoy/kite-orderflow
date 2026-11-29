"""
data_fetcher.py - Real-Time Tick Streamer & Options Orderflow Processor

Connects to Zerodha Kite WebSocket API (KiteTicker) in full mode.
- Ingests real-time ticks for NIFTY, BANKNIFTY, SENSEX (Spot, Futures, ATM +-10 Options).
- Reconstructs bid/ask aggressor orderflow (Lee-Ready algorithm).
- Computes delta volume and tracks 5 levels of market depth.
- Flushes tick batches asynchronously to local CSV storage (data/{index}/kite_ticks_{date}.csv).
- Broadcasts real-time tick events over WebSocket on ws://localhost:8765.
- Includes automated reconnection watchdog and end-of-day market-close auto-shutdown.
"""

import time
import os
import sys
import traceback
import queue
import asyncio
import threading
import json
from datetime import datetime
import pandas as pd

try:
    import websockets
    from kiteconnect import KiteConnect, KiteTicker
except ImportError:
    print("Please install requirements: pip install kiteconnect websockets pandas")
    sys.exit(1)

import config

# ==========================================
# CONFIGURATION & ACCESS TOKEN
# ==========================================
KITE_API_KEY = config.KITE_API_KEY
KITE_ACCESS_TOKEN = config.get_access_token()

if not KITE_ACCESS_TOKEN:
    print("\n[-] No valid Kite access token found!")
    print("[-] Please run 'python update_token.py' first to authenticate.\n")
    sys.exit(1)

OUTPUT_DIR = config.DATA_DIR
for idx in ["nifty", "banknifty", "sensex", "stocks"]:
    os.makedirs(os.path.join(OUTPUT_DIR, idx), exist_ok=True)

# ==========================================
# TICK BUFFER & STORAGE
# ==========================================
tick_buffer = []
BUFFER_LIMIT = 50
LAST_FLUSH_TIME = time.time()
LAST_TICK_TIME = time.time()
token_to_symbol = {}
token_to_index = {}  # Maps token -> "nifty", "banknifty", or "sensex"

# Keep track of previous ticks to calculate delta volume
prev_ticks = {}

# CSV Writer Queue
csv_queue = queue.Queue()

# WebSocket clients
connected_clients = set()

def csv_writer_worker():
    """Background worker that flushes batches of ticks to partitioned CSV files."""
    while True:
        try:
            ticks_batch = csv_queue.get()
            if ticks_batch is None:
                break
                
            df = pd.DataFrame(ticks_batch)
            df['index_group'] = df['symbol'].apply(lambda s: 
                "sensex" if s.startswith("BSE:") or "SENSEX" in s else 
                "banknifty" if s == "NSE:NIFTY BANK" or s.startswith("BANKNIFTY") else 
                "nifty" if s == "NSE:NIFTY 50" or (s.startswith("NIFTY") and len(s) > 5 and s[5].isdigit()) else 
                "stocks"
            )
            
            for idx_group, group_df in df.groupby('index_group'):
                group_df = group_df.drop(columns=['index_group'])
                csv_file = os.path.join(OUTPUT_DIR, idx_group, f"kite_ticks_{datetime.now().strftime('%Y%m%d')}.csv")
                append = os.path.exists(csv_file)
                group_df.to_csv(csv_file, mode='a', header=not append, index=False)
                
            csv_queue.task_done()
        except Exception as e:
            print(f"Error writing to CSV: {e}")

# Start background CSV writer thread
csv_thread = threading.Thread(target=csv_writer_worker, daemon=True)
csv_thread.start()

def flush_buffer_to_csv():
    """Queues buffered ticks to the CSV worker thread."""
    global tick_buffer, LAST_FLUSH_TIME
    if not tick_buffer:
        return
    csv_queue.put(list(tick_buffer))
    tick_buffer.clear()
    LAST_FLUSH_TIME = time.time()

def broadcast_ticks(processed_ticks):
    """Broadcasts ticks to all connected frontend clients."""
    if not connected_clients:
        return
    try:
        message = json.dumps(processed_ticks)
        if loop and loop.is_running():
            clients_snapshot = list(connected_clients)
            if clients_snapshot:
                loop.call_soon_threadsafe(websockets.broadcast, clients_snapshot, message)
    except Exception:
        pass

async def ws_handler(websocket):
    """Handles WebSocket client connections."""
    connected_clients.add(websocket)
    now_str = datetime.now().strftime('%H:%M:%S')
    print(f"[{now_str}] Client connected to ws://{config.WS_HOST}:{config.WS_PORT}. Total clients: {len(connected_clients)}")
    try:
        await websocket.wait_closed()
    finally:
        connected_clients.discard(websocket)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Client disconnected. Total clients: {len(connected_clients)}")

loop = None

async def start_websocket_server():
    """Starts the internal WebSocket server for backend streaming."""
    global loop
    loop = asyncio.get_running_loop()
    print(f"Starting internal WebSocket Server on ws://{config.WS_HOST}:{config.WS_PORT} ...")
    async with websockets.serve(ws_handler, config.WS_HOST, config.WS_PORT, ping_interval=20, ping_timeout=20, max_size=None):
        await asyncio.Future()

def on_ticks(ws, ticks):
    """Callback fired on every incoming Kite WebSocket tick."""
    global LAST_TICK_TIME
    try:
        now = datetime.now()
        processed_ticks = []
        for tick in ticks:
            token = tick['instrument_token']
            symbol = token_to_symbol.get(token, str(token))
            
            ltp = float(tick.get('last_price', 0))
            if ltp <= 0:
                continue
            
            volume = int(tick.get('volume_traded', 0))
            depth = tick.get('depth', {})
            
            # Infer orderflow (Buy vs Sell volume) via best bid/ask matching
            delta_vol = 0
            buy_vol = 0
            sell_vol = 0
            prev_tick = prev_ticks.get(token)
            
            if prev_tick and 'volume_traded' in prev_tick and 'depth' in prev_tick:
                vol_diff = volume - prev_tick['volume_traded']
                if vol_diff > 0:
                    prev_asks = prev_tick['depth'].get('sell', [])
                    prev_bids = prev_tick['depth'].get('buy', [])
                    
                    best_ask = prev_asks[0]['price'] if prev_asks and prev_asks[0]['price'] > 0 else float('inf')
                    best_bid = prev_bids[0]['price'] if prev_bids and prev_bids[0]['price'] > 0 else 0
                    
                    if ltp >= best_ask:
                        delta_vol = vol_diff   # Aggressive Buy (Hitting the Ask)
                        buy_vol = vol_diff
                    elif ltp <= best_bid:
                        delta_vol = -vol_diff  # Aggressive Sell (Dumping at the Bid)
                        sell_vol = vol_diff
                        
            prev_ticks[token] = tick
            
            # Flatten 5 levels of market depth
            depth_data = {}
            for i in range(5):
                buy_level = depth.get('buy', [])[i] if i < len(depth.get('buy', [])) else {}
                sell_level = depth.get('sell', [])[i] if i < len(depth.get('sell', [])) else {}
                
                depth_data[f'bid_price_{i}'] = float(buy_level.get('price', 0.0))
                depth_data[f'bid_qty_{i}'] = int(buy_level.get('quantity', 0))
                depth_data[f'ask_price_{i}'] = float(sell_level.get('price', 0.0))
                depth_data[f'ask_qty_{i}'] = int(sell_level.get('quantity', 0))

            tick_dict = {
                'timestamp': now.strftime('%Y-%m-%d %H:%M:%S.%f'),
                'symbol': symbol,
                'ltp': ltp,
                'volume': volume,
                'oi': tick.get('oi', 0),
                'tick_vol_diff': volume - (prev_tick.get('volume_traded', 0) if prev_tick else 0),
                'buy_vol': buy_vol,
                'sell_vol': sell_vol,
                **depth_data
            }
            tick_buffer.append(tick_dict)
            processed_ticks.append(tick_dict)
            
        if processed_ticks:
            LAST_TICK_TIME = time.time()
            broadcast_ticks(processed_ticks)
            
        if len(tick_buffer) >= BUFFER_LIMIT or (time.time() - LAST_FLUSH_TIME >= 1.5 and tick_buffer):
            flush_buffer_to_csv()
            
    except Exception as e:
        print(f"Error parsing tick: {e}")
        traceback.print_exc()

def on_connect(ws, response):
    now_str = datetime.now().strftime('%H:%M:%S')
    print(f"[{now_str}] Connected to Kite WebSocket!")
    tokens = list(token_to_symbol.keys())
    if tokens:
        ws.subscribe(tokens)
        ws.set_mode(ws.MODE_FULL, tokens)
        print(f"Subscribed to {len(tokens)} instruments in MODE_FULL.")

def on_error(ws, code, reason):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Kite WebSocket Error: {code} - {reason}")

def on_reconnect(ws, attempts_count):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Reconnecting to Kite WebSocket (Attempt #{attempts_count})...")

def on_noreconnect(ws):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] WARNING: Maximum reconnection attempts reached.")

def on_close(ws, code, reason):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Kite WebSocket closed: {code} - {reason}")
    flush_buffer_to_csv()

def get_nearest_future(kite, index_cfg):
    """Finds the current active monthly futures contract."""
    try:
        instruments = kite.instruments(index_cfg["segment"])
        futs = [inst for inst in instruments if inst['name'] == index_cfg["name"] and inst['segment'] == index_cfg["fut_segment"]]
        if not futs:
            return None
        
        futs.sort(key=lambda x: x['expiry'])
        today = datetime.now().date()
        valid_futs = [inst for inst in futs if inst['expiry'] >= today]
        return valid_futs[0] if valid_futs else None
    except Exception as e:
        print(f"Error fetching nearest future: {e}")
        return None

def get_expiry_and_atm(kite, index_cfg):
    """Calculates dynamic ATM strike based on live spot quote."""
    instruments = kite.instruments(index_cfg["segment"])
    options = [inst for inst in instruments if inst['name'] == index_cfg["name"] and inst['segment'] == index_cfg["opt_segment"]]
    
    if not options:
        return None, None, []
        
    options.sort(key=lambda x: x['expiry'])
    today = datetime.now().date()
    valid_expiries = sorted(list(set([inst['expiry'] for inst in options if inst['expiry'] >= today])))
    if not valid_expiries:
        return None, None, []
        
    next_expiry = valid_expiries[0]
    expiry_options = [inst for inst in options if inst['expiry'] == next_expiry]
    
    spot_segment, spot_symbol = index_cfg["spot"].split(":")
    spot_instruments = kite.instruments(spot_segment)
    spot_inst = next((inst for inst in spot_instruments if inst['tradingsymbol'] == spot_symbol), None)
    
    if spot_inst:
        quote = kite.quote([index_cfg["spot"]])
        ltp = quote.get(index_cfg["spot"], {}).get("last_price", 0)
    else:
        ltp = 0
        
    if ltp == 0:
        print(f"Could not fetch {index_cfg['spot']} Spot LTP.")
        return next_expiry, 0, expiry_options
        
    step = index_cfg["step"]
    atm_strike = round(ltp / step) * step
    return next_expiry, atm_strike, expiry_options

def main():
    # Terminate any duplicate data_fetcher instances to release local ports
    try:
        import psutil
        curr_proc = psutil.Process()
        ignore_pids = {curr_proc.pid} | {p.pid for p in curr_proc.parents()}
        for p in psutil.process_iter(['pid', 'name', 'cmdline']):
            if p.info['pid'] not in ignore_pids and p.info['name'] and 'python' in p.info['name'].lower() and p.info['cmdline']:
                if any(str(arg).endswith('data_fetcher.py') for arg in p.info['cmdline']):
                    print(f"Terminating duplicate data_fetcher process (PID {p.info['pid']})...")
                    p.terminate()
                    p.wait(timeout=3)
        time.sleep(1)
    except Exception:
        pass

    print("Initializing Kite API...")
    kite = KiteConnect(api_key=KITE_API_KEY)
    kite.set_access_token(KITE_ACCESS_TOKEN)
    
    try:
        profile = kite.profile()
        print(f"Logged in as {profile.get('user_name', 'Unknown')} ({profile.get('user_id', '')})")
    except Exception as e:
        print(f"Failed to authenticate with Kite: {e}")
        print("Please run 'python update_token.py' to generate a fresh token.")
        return

    indices = {
        "nifty": {"segment": "NFO", "opt_segment": "NFO-OPT", "fut_segment": "NFO-FUT", "name": "NIFTY", "spot": "NSE:NIFTY 50", "step": 50, "strike_range": 10},
        "banknifty": {"segment": "NFO", "opt_segment": "NFO-OPT", "fut_segment": "NFO-FUT", "name": "BANKNIFTY", "spot": "NSE:NIFTY BANK", "step": 100, "strike_range": 15},
        "sensex": {"segment": "BFO", "opt_segment": "BFO-OPT", "fut_segment": "BFO-FUT", "name": "SENSEX", "spot": "BSE:SENSEX", "step": 100, "strike_range": 15}
    }
    
    for idx_key, cfg in indices.items():
        print(f"Fetching {idx_key.upper()} expiries and ATM...")
        next_expiry, atm_strike, expiry_options = get_expiry_and_atm(kite, cfg)
        
        if not atm_strike:
            print(f"Failed to determine ATM strike for {idx_key}.")
            continue
            
        print(f"{idx_key.upper()} -> Expiry: {next_expiry} | ATM Strike: {atm_strike}")
        
        r = cfg.get("strike_range", 10)
        target_strikes = [atm_strike + (i * cfg["step"]) for i in range(-r, r + 1)]
        target_instruments = [inst for inst in expiry_options if inst['strike'] in target_strikes]
        
        fut_inst = get_nearest_future(kite, cfg)
        if fut_inst:
            target_instruments.append(fut_inst)
            print(f"{idx_key.upper()} -> Future: {fut_inst['tradingsymbol']}")
            
        for inst in target_instruments:
            token_to_symbol[inst['instrument_token']] = inst['tradingsymbol']
            token_to_index[inst['instrument_token']] = idx_key
            
        spot_segment, spot_symbol = cfg["spot"].split(":")
        spot_instruments = kite.instruments(spot_segment)
        spot_inst = next((inst for inst in spot_instruments if inst['tradingsymbol'] == spot_symbol or inst.get('name') == spot_symbol), None)
        if spot_inst:
            token_to_symbol[spot_inst['instrument_token']] = cfg["spot"]
            token_to_index[spot_inst['instrument_token']] = idx_key
            print(f"{idx_key.upper()} -> Subscribed to Spot Underlying ({cfg['spot']})")

    print(f"Found {len(token_to_symbol)} Total Instruments. Subscribing to Kite Live Stream...")

    kws = KiteTicker(KITE_API_KEY, KITE_ACCESS_TOKEN, reconnect=True, reconnect_max_tries=300, reconnect_max_delay=30)
    kws.on_ticks = on_ticks
    kws.on_connect = on_connect
    kws.on_close = on_close
    kws.on_error = on_error
    kws.on_reconnect = on_reconnect
    kws.on_noreconnect = on_noreconnect

    started_before_close = datetime.now() < datetime.now().replace(hour=15, minute=30, second=0, microsecond=0)

    def watchdog_worker():
        """Monitors connection health and tick flow during market hours (09:15 to 15:30), auto-exiting at 15:35."""
        print("[Watchdog] Market-hours health monitor thread started.")
        time.sleep(30)
        while True:
            try:
                now = datetime.now()
                market_open = now.replace(hour=9, minute=15, second=0, microsecond=0)
                market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
                market_shutdown = now.replace(hour=15, minute=35, second=0, microsecond=0)
                
                # Clean auto-shutdown at end of day
                if started_before_close and now >= market_shutdown:
                    print(f"[{now.strftime('%H:%M:%S')}] [Watchdog] Market closed. Flushing buffer and exiting cleanly...")
                    flush_buffer_to_csv()
                    time.sleep(2)
                    try:
                        kws.close()
                    except Exception:
                        pass
                    os._exit(0)
                
                if market_open <= now <= market_close:
                    elapsed_since_tick = time.time() - LAST_TICK_TIME
                    if not kws.is_connected():
                        print(f"[{now.strftime('%H:%M:%S')}] [Watchdog] Reconnecting Kite WebSocket...")
                        try:
                            kws.connect(threaded=True)
                        except Exception as ex:
                            print(f"[Watchdog] Reconnect error: {ex}")
                    elif elapsed_since_tick > 60.0:
                        print(f"[{now.strftime('%H:%M:%S')}] [Watchdog] No ticks received for {int(elapsed_since_tick)}s. Re-subscribing...")
                        tokens = list(token_to_symbol.keys())
                        if tokens:
                            try:
                                kws.subscribe(tokens)
                                kws.set_mode(kws.MODE_FULL, tokens)
                            except Exception as ex:
                                print(f"[Watchdog] Subscription error: {ex}")
                time.sleep(15)
            except Exception:
                time.sleep(15)

    threading.Thread(target=watchdog_worker, daemon=True).start()

    try:
        kws.connect(threaded=True)
        asyncio.run(start_websocket_server())
    except KeyboardInterrupt:
        print("Stopping feed...")
        flush_buffer_to_csv()
        kws.close()
        print("Exiting.")

if __name__ == "__main__":
    main()

