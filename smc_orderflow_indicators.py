import pandas as pd
import numpy as np

def detect_swings(df, k=3):
    """
    Detect swing highs and swing lows.
    k: number of candles required on both sides to confirm a swing.
    Returns df with 'swing_high' and 'swing_low' boolean columns.
    """
    df['swing_high'] = False
    df['swing_low'] = False
    
    for i in range(k, len(df) - k):
        window = df['high'].iloc[i-k:i+k+1]
        if df['high'].iloc[i] == window.max():
            df.at[df.index[i], 'swing_high'] = True
            
        window = df['low'].iloc[i-k:i+k+1]
        if df['low'].iloc[i] == window.min():
            df.at[df.index[i], 'swing_low'] = True
            
    return df

def detect_structure_bos_choch(df, k=3):
    """
    Causal detection of Break of Structure (BOS) and Change of Character (CHoCH).
    A swing pivot at index p is only confirmed when candle p+k closes (i.e. p <= i - k).
    """
    df['BOS'] = 0
    df['CHoCH'] = 0
    
    last_swing_high = None
    last_swing_low = None
    trend = 0
    
    for i in range(len(df)):
        if i >= k:
            p = i - k
            if df['swing_high'].iloc[p]:
                last_swing_high = df['high'].iloc[p]
            if df['swing_low'].iloc[p]:
                last_swing_low = df['low'].iloc[p]
            
        if last_swing_high is not None and df['close'].iloc[i] > last_swing_high:
            valid_vol = True
            if 'rvol' in df.columns and pd.notna(df['rvol'].iloc[i]) and df['rvol'].iloc[i] < 1.5:
                valid_vol = False
                
            if valid_vol:
                if trend == 1:
                    df.at[df.index[i], 'BOS'] = 1
                elif trend == -1:
                    df.at[df.index[i], 'CHoCH'] = 1
                    trend = 1
                last_swing_high = None
            
        if last_swing_low is not None and df['close'].iloc[i] < last_swing_low:
            valid_vol = True
            if 'rvol' in df.columns and pd.notna(df['rvol'].iloc[i]) and df['rvol'].iloc[i] < 1.5:
                valid_vol = False
                
            if valid_vol:
                if trend == -1:
                    df.at[df.index[i], 'BOS'] = -1
                elif trend == 1:
                    df.at[df.index[i], 'CHoCH'] = -1
                    trend = -1
                last_swing_low = None
            
    return df

def detect_fvg(df):
    """
    Detect Fair Value Gaps (FVG).
    Marks both i-1 (the candle forming the gap) and i (the confirmation candle where the gap becomes active).
    """
    df['bullish_fvg'] = False
    df['bearish_fvg'] = False
    df['fvg_top'] = np.nan
    df['fvg_bottom'] = np.nan
    
    for i in range(2, len(df)):
        c0_high = df['high'].iloc[i-2]
        c0_low = df['low'].iloc[i-2]
        c2_high = df['high'].iloc[i]
        c2_low = df['low'].iloc[i]
        
        if c2_low > c0_high:
            df.at[df.index[i-1], 'bullish_fvg'] = True
            df.at[df.index[i-1], 'fvg_top'] = c2_low
            df.at[df.index[i-1], 'fvg_bottom'] = c0_high
            df.at[df.index[i], 'bullish_fvg'] = True
            df.at[df.index[i], 'fvg_top'] = c2_low
            df.at[df.index[i], 'fvg_bottom'] = c0_high
            
        if c2_high < c0_low:
            df.at[df.index[i-1], 'bearish_fvg'] = True
            df.at[df.index[i-1], 'fvg_top'] = c0_low
            df.at[df.index[i-1], 'fvg_bottom'] = c2_high
            df.at[df.index[i], 'bearish_fvg'] = True
            df.at[df.index[i], 'fvg_top'] = c0_low
            df.at[df.index[i], 'fvg_bottom'] = c2_high
            
    return df

def detect_order_blocks(df):
    """
    Detect Order Blocks.
    Marks both i-1 (the origin base candle) and i (the confirmation breakout candle where the OB becomes active).
    """
    df['bullish_ob'] = False
    df['bearish_ob'] = False
    
    for i in range(1, len(df)):
        if df['close'].iloc[i] > df['open'].iloc[i] and df['close'].iloc[i-1] < df['open'].iloc[i-1]:
            if df['close'].iloc[i] > df['high'].iloc[i-1]:
                df.at[df.index[i-1], 'bullish_ob'] = True
                df.at[df.index[i], 'bullish_ob'] = True
                
        if df['close'].iloc[i] < df['open'].iloc[i] and df['close'].iloc[i-1] > df['open'].iloc[i-1]:
            if df['close'].iloc[i] < df['low'].iloc[i-1]:
                df.at[df.index[i-1], 'bearish_ob'] = True
                df.at[df.index[i], 'bearish_ob'] = True
                
    return df

def detect_liquidity_sweeps(df, k=3):
    """
    Causal detection of Liquidity Sweeps.
    A swing pivot at index p is only confirmed at candle p+k (i.e. p <= i - k).
    """
    df['bsl_sweep'] = False
    df['ssl_sweep'] = False
    
    last_swing_high = None
    last_swing_low = None
    
    for i in range(len(df)):
        if i >= k:
            p = i - k
            if df['swing_high'].iloc[p]:
                last_swing_high = df['high'].iloc[p]
            if df['swing_low'].iloc[p]:
                last_swing_low = df['low'].iloc[p]
            
        if last_swing_high is not None and df['high'].iloc[i] > last_swing_high and df['close'].iloc[i] < last_swing_high:
            df.at[df.index[i], 'bsl_sweep'] = True
            
        if last_swing_low is not None and df['low'].iloc[i] < last_swing_low and df['close'].iloc[i] > last_swing_low:
            df.at[df.index[i], 'ssl_sweep'] = True
            
    return df

def detect_cvd_divergence(df, window=10):
    df['bullish_div'] = False
    df['bearish_div'] = False
    
    if 'cum_delta' not in df.columns:
        return df
        
    for i in range(window, len(df)):
        recent_price_low = df['low'].iloc[i-window:i].min()
        recent_price_high = df['high'].iloc[i-window:i].max()
        
        current_low = df['low'].iloc[i]
        current_high = df['high'].iloc[i]
        
        recent_cvd_low = df['cum_delta'].iloc[i-window:i].min()
        recent_cvd_high = df['cum_delta'].iloc[i-window:i].max()
        
        current_cvd = df['cum_delta'].iloc[i]
        
        if current_low < recent_price_low and current_cvd > recent_cvd_low:
            df.at[df.index[i], 'bullish_div'] = True
            
        if current_high > recent_price_high and current_cvd < recent_cvd_high:
            df.at[df.index[i], 'bearish_div'] = True
            
    return df

def calculate_bar_vpoc(raw_ticks_df):
    pass

def align_multi_timeframes(df_1m, df_5m, df_15m):
    htf_features_15m = df_15m[['bullish_fvg', 'bearish_fvg', 'bullish_ob', 'bearish_ob', 'bsl_sweep', 'ssl_sweep']].copy()
    htf_features_15m.columns = [f'15m_{col}' for col in htf_features_15m.columns]
    
    htf_features_5m = df_5m[['bullish_fvg', 'bearish_fvg', 'bullish_ob', 'bearish_ob', 'bsl_sweep', 'ssl_sweep']].copy()
    htf_features_5m.columns = [f'5m_{col}' for col in htf_features_5m.columns]
    
    # SHIFT HTF features by 1 to prevent lookahead bias! 
    # A 09:15 candle (09:15-09:29) features are only known at 09:30.
    htf_features_15m = htf_features_15m.shift(1)
    htf_features_5m = htf_features_5m.shift(1)
    
    df_1m = df_1m.join(htf_features_15m, how='left').ffill()
    df_1m = df_1m.join(htf_features_5m, how='left').ffill()
    
    for col in df_1m.columns:
        if col.startswith('15m_') or col.startswith('5m_'):
            df_1m[col] = df_1m[col].fillna(False)
            
    return df_1m
