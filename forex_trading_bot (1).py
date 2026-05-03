"""
╔══════════════════════════════════════════════════════════════╗
║         FOREX SMART TRADING BOT - Core Engine               ║
║   Strategies: Order Block | FVG | Volume | RSI | S&R        ║
╚══════════════════════════════════════════════════════════════╝

INSTALL REQUIRED LIBRARIES:
    pip install MetaTrader5 pandas numpy

Download MetaTrader5: https://www.metatrader5.com/
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import threading
import time
import random
from datetime import datetime

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False

# ═══════════════════════════════════════════════════════════════
#  STRATEGY ENGINE
# ═══════════════════════════════════════════════════════════════
class ForexStrategyEngine:

    def __init__(self, rsi_period=14, ob_lookback=10, volume_mult=1.5):
        self.rsi_period  = rsi_period
        self.ob_lookback = ob_lookback
        self.volume_mult = volume_mult

    # ── RSI ────────────────────────────────────────────────────
    def calculate_rsi(self, closes):
        if len(closes) < self.rsi_period + 1:
            return 50.0
        deltas = [closes[i] - closes[i-1] for i in range(1, len(closes))]
        gains  = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]
        avg_gain = sum(gains[-self.rsi_period:]) / self.rsi_period
        avg_loss = sum(losses[-self.rsi_period:]) / self.rsi_period
        if avg_loss == 0:
            return 100.0
        rs  = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return round(rsi, 2)

    # ── Support & Resistance ───────────────────────────────────
    def find_support_resistance(self, highs, lows, closes, lookback=20):
        if len(highs) < lookback:
            return None
        recent_highs = highs[-lookback:]
        recent_lows  = lows[-lookback:]
        resistance   = max(recent_highs)
        support      = min(recent_lows)
        current      = closes[-1]
        return {
            "resistance":      round(resistance, 5),
            "support":         round(support, 5),
            "near_resistance": current >= resistance * 0.998,
            "near_support":    current <= support   * 1.002
        }

    # ── Order Block ────────────────────────────────────────────
    def find_order_block(self, opens, highs, lows, closes):
        if len(closes) < self.ob_lookback + 2:
            return None
        ob_signals = []
        for i in range(2, min(self.ob_lookback, len(closes) - 1)):
            idx      = -(i + 1)
            curr_idx = -i
            body_size   = abs(closes[idx] - opens[idx])
            candle_range = highs[idx] - lows[idx]
            if candle_range == 0:
                continue
            body_ratio = body_size / candle_range

            # Bullish Order Block
            if (closes[idx] < opens[idx] and body_ratio > 0.6 and
                    closes[curr_idx] > opens[curr_idx] and
                    closes[curr_idx] > highs[idx]):
                ob_signals.append({
                    "type":     "BULLISH_OB",
                    "level":    lows[idx],
                    "top":      opens[idx],
                    "strength": body_ratio
                })
            # Bearish Order Block
            if (closes[idx] > opens[idx] and body_ratio > 0.6 and
                    closes[curr_idx] < opens[curr_idx] and
                    closes[curr_idx] < lows[idx]):
                ob_signals.append({
                    "type":     "BEARISH_OB",
                    "level":    highs[idx],
                    "bottom":   opens[idx],
                    "strength": body_ratio
                })
        return ob_signals[-1] if ob_signals else None

    # ── Fair Value Gap ─────────────────────────────────────────
    def find_fvg(self, highs, lows, closes):
        if len(closes) < 5:
            return None
        fvg_list = []
        for i in range(2, min(8, len(closes))):
            c1_high = highs[-(i+1)]
            c3_low  = lows[-(i-1)]
            c3_high = highs[-(i-1)]
            c1_low  = lows[-(i+1)]
            current = closes[-1]

            # Bullish FVG
            if c3_low > c1_high and c1_high <= current <= c3_low:
                fvg_list.append({
                    "type":         "BULLISH_FVG",
                    "top":          c3_low,
                    "bottom":       c1_high,
                    "gap":          round(c3_low - c1_high, 5),
                    "price_in_gap": True
                })
            # Bearish FVG
            if c1_low > c3_high and c3_high <= current <= c1_low:
                fvg_list.append({
                    "type":         "BEARISH_FVG",
                    "top":          c1_low,
                    "bottom":       c3_high,
                    "gap":          round(c1_low - c3_high, 5),
                    "price_in_gap": True
                })
        return fvg_list[0] if fvg_list else None

    # ── Volume ─────────────────────────────────────────────────
    def analyze_volume(self, volumes, closes):
        if len(volumes) < 20:
            return {"signal": "NEUTRAL", "ratio": 1.0}
        avg_volume     = sum(volumes[-20:]) / 20
        current_volume = volumes[-1]
        if avg_volume == 0:
            return {"signal": "NEUTRAL", "ratio": 1.0}
        ratio = current_volume / avg_volume
        if ratio >= self.volume_mult:
            sig = "BULLISH_VOLUME" if closes[-1] > closes[-2] else "BEARISH_VOLUME"
            return {"signal": sig, "ratio": round(ratio, 2)}
        return {"signal": "NORMAL_VOLUME", "ratio": round(ratio, 2)}

    # ── Final Signal ───────────────────────────────────────────
    def get_final_signal(self, opens, highs, lows, closes, volumes):
        rsi = self.calculate_rsi(closes)
        sr  = self.find_support_resistance(highs, lows, closes)
        ob  = self.find_order_block(opens, highs, lows, closes)
        fvg = self.find_fvg(highs, lows, closes)
        vol = self.analyze_volume(volumes, closes)

        buy_score  = 0
        sell_score = 0
        reasons    = []

        # RSI
        if rsi < 30:
            buy_score += 2
            reasons.append(f"RSI={rsi} — Oversold (BUY zone)")
        elif rsi > 70:
            sell_score += 2
            reasons.append(f"RSI={rsi} — Overbought (SELL zone)")
        else:
            reasons.append(f"RSI={rsi} — Neutral")

        # Support & Resistance
        if sr:
            if sr["near_support"]:
                buy_score += 2
                reasons.append(f"Near Support ({sr['support']}) — BUY opportunity")
            elif sr["near_resistance"]:
                sell_score += 2
                reasons.append(f"Near Resistance ({sr['resistance']}) — SELL opportunity")
            else:
                reasons.append(f"S={sr['support']} | R={sr['resistance']}")

        # Order Block
        if ob:
            if ob["type"] == "BULLISH_OB":
                buy_score += 3
                reasons.append(f"Bullish Order Block found (Level: {ob['level']:.5f})")
            elif ob["type"] == "BEARISH_OB":
                sell_score += 3
                reasons.append(f"Bearish Order Block found (Level: {ob['level']:.5f})")
        else:
            reasons.append("No Order Block detected")

        # FVG
        if fvg:
            if fvg["type"] == "BULLISH_FVG":
                buy_score += 2
                reasons.append(f"Bullish FVG — Price inside gap (Gap: {fvg['gap']:.5f})")
            elif fvg["type"] == "BEARISH_FVG":
                sell_score += 2
                reasons.append(f"Bearish FVG — Price inside gap (Gap: {fvg['gap']:.5f})")
        else:
            reasons.append("No FVG detected")

        # Volume
        if vol["signal"] == "BULLISH_VOLUME":
            buy_score += 1
            reasons.append(f"High Bullish Volume ({vol['ratio']}x average)")
        elif vol["signal"] == "BEARISH_VOLUME":
            sell_score += 1
            reasons.append(f"High Bearish Volume ({vol['ratio']}x average)")
        else:
            reasons.append(f"Normal Volume ({vol['ratio']}x average)")

        # Final Decision
        confidence = max(buy_score, sell_score) / 10 * 100

        if buy_score >= 6:
            signal = "BUY"
        elif sell_score >= 6:
            signal = "SELL"
        elif buy_score >= 4:
            signal = "WEAK BUY"
        elif sell_score >= 4:
            signal = "WEAK SELL"
        else:
            signal = "WAIT"

        return {
            "signal":     signal,
            "buy_score":  buy_score,
            "sell_score": sell_score,
            "confidence": round(confidence, 1),
            "rsi":        rsi,
            "reasons":    reasons
        }


# ═══════════════════════════════════════════════════════════════
#  MT5 TRADE MANAGER
# ═══════════════════════════════════════════════════════════════
class MT5TradeManager:

    TIMEFRAMES = {
        "M1":  mt5.TIMEFRAME_M1  if MT5_AVAILABLE else 1,
        "M5":  mt5.TIMEFRAME_M5  if MT5_AVAILABLE else 5,
        "M15": mt5.TIMEFRAME_M15 if MT5_AVAILABLE else 15,
        "M30": mt5.TIMEFRAME_M30 if MT5_AVAILABLE else 30,
        "H1":  mt5.TIMEFRAME_H1  if MT5_AVAILABLE else 60,
        "H4":  mt5.TIMEFRAME_H4  if MT5_AVAILABLE else 240,
    }

    def connect(self, login, password, server):
        if not MT5_AVAILABLE:
            return False, "MT5 not installed. Run: pip install MetaTrader5"
        if not mt5.initialize():
            return False, "MT5 failed to start"
        authorized = mt5.login(login=int(login), password=password, server=server)
        if not authorized:
            mt5.shutdown()
            return False, f"Login failed: {mt5.last_error()}"
        info = mt5.account_info()
        return True, f"Connected! Balance: {info.balance} {info.currency}"

    def disconnect(self):
        if MT5_AVAILABLE:
            mt5.shutdown()

    def get_candles(self, symbol, timeframe_str, count=100):
        tf    = self.TIMEFRAMES.get(timeframe_str, mt5.TIMEFRAME_H1)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        if rates is None or len(rates) == 0:
            return None
        return (
            [r['open']        for r in rates],
            [r['high']        for r in rates],
            [r['low']         for r in rates],
            [r['close']       for r in rates],
            [r['tick_volume'] for r in rates],
        )

    def place_order(self, symbol, signal, lot, sl_pips, tp_pips, magic=12345):
        tick = mt5.symbol_info_tick(symbol)
        info = mt5.symbol_info(symbol)
        if not tick or not info:
            return False, "Symbol info not found"

        pip = info.point * (100 if "JPY" in symbol else 10)

        if "BUY" in signal:
            order_type = mt5.ORDER_TYPE_BUY
            price = tick.ask
            sl    = price - sl_pips * pip
            tp    = price + tp_pips * pip
        elif "SELL" in signal:
            order_type = mt5.ORDER_TYPE_SELL
            price = tick.bid
            sl    = price + sl_pips * pip
            tp    = price - tp_pips * pip
        else:
            return False, "WAIT signal — no trade placed"

        request = {
            "action":       mt5.TRADE_ACTION_DEAL,
            "symbol":       symbol,
            "volume":       float(lot),
            "type":         order_type,
            "price":        price,
            "sl":           round(sl, info.digits),
            "tp":           round(tp, info.digits),
            "magic":        magic,
            "comment":      "SmartBot",
            "type_time":    mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return False, f"Trade failed: {result.retcode} — {result.comment}"
        return True, f"Trade opened! Ticket: {result.order}"

    def close_all_trades(self, symbol):
        positions = mt5.positions_get(symbol=symbol)
        if not positions:
            return "No open trades"
        closed = 0
        for pos in positions:
            tick = mt5.symbol_info_tick(symbol)
            if pos.type == mt5.ORDER_TYPE_BUY:
                price, order_type = tick.bid, mt5.ORDER_TYPE_SELL
            else:
                price, order_type = tick.ask, mt5.ORDER_TYPE_BUY
            request = {
                "action":       mt5.TRADE_ACTION_DEAL,
                "symbol":       symbol,
                "volume":       pos.volume,
                "type":         order_type,
                "position":     pos.ticket,
                "price":        price,
                "magic":        12345,
                "comment":      "SmartBot-Close",
                "type_time":    mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_IOC,
            }
            mt5.order_send(request)
            closed += 1
        return f"{closed} trade(s) closed"


# ═══════════════════════════════════════════════════════════════
#  DEMO DATA GENERATOR
# ═══════════════════════════════════════════════════════════════
class DemoDataGenerator:

    def __init__(self):
        self.base_price = 1.08500

    def get_demo_candles(self, symbol="EURUSD", count=100):
        opens, highs, lows, closes, volumes = [], [], [], [], []
        price = self.base_price
        for _ in range(count):
            change = (random.random() - 0.5) * 0.002
            o = price
            c = price + change
            h = max(o, c) + random.random() * 0.001
            l = min(o, c) - random.random() * 0.001
            v = random.randint(500, 5000)
            opens.append(o); highs.append(h); lows.append(l)
            closes.append(c); volumes.append(v)
            price = c
        return opens, highs, lows, closes, volumes


# ═══════════════════════════════════════════════════════════════
#  GUI
# ═══════════════════════════════════════════════════════════════
class ForexBotGUI:

    def __init__(self, root):
        self.root      = root
        self.root.title("Forex Smart Trading Bot")
        self.root.geometry("900x700")
        self.root.configure(bg="#0d1117")
        self.engine    = ForexStrategyEngine()
        self.mt5_mgr   = MT5TradeManager() if MT5_AVAILABLE else None
        self.demo_gen  = DemoDataGenerator()
        self.running   = False
        self.connected = False
        self.demo_mode = True
        self._build_ui()
        self._log("Bot started. Connect to MT5 or use Demo Mode.")
        if not MT5_AVAILABLE:
            self._log("WARNING: MT5 not installed — running in Demo Mode")
            self._log("Install: pip install MetaTrader5")

    def _build_ui(self):
        DARK  = "#0d1117"; CARD  = "#161b22"
        GREEN = "#00ff88"; RED   = "#ff4757"
        BLUE  = "#58a6ff"; GRAY  = "#8b949e"
        WHITE = "#f0f6fc"

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook",     background=DARK, borderwidth=0)
        style.configure("TNotebook.Tab", background=CARD, foreground=GRAY,
                        padding=[15, 8], font=("Consolas", 10, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", "#21262d")],
                  foreground=[("selected", GREEN)])

        # Header
        header = tk.Frame(self.root, bg="#161b22", height=60)
        header.pack(fill="x")
        tk.Label(header, text="FOREX SMART TRADING BOT",
                 font=("Consolas", 16, "bold"), bg="#161b22", fg=GREEN
                 ).pack(side="left", padx=20, pady=12)
        tk.Label(header, text="Order Block | FVG | Volume | RSI | S&R",
                 font=("Consolas", 9), bg="#161b22", fg=GRAY
                 ).pack(side="left")
        self.status_label = tk.Label(header, text="● OFFLINE",
                                     font=("Consolas", 10, "bold"),
                                     bg="#161b22", fg=RED)
        self.status_label.pack(side="right", padx=20)

        # Tabs
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=10, pady=5)
        tab1 = tk.Frame(nb, bg=DARK)
        tab2 = tk.Frame(nb, bg=DARK)
        tab3 = tk.Frame(nb, bg=DARK)
        nb.add(tab1, text="  Connection  ")
        nb.add(tab2, text="  Settings  ")
        nb.add(tab3, text="  Signal Log  ")

        # ── Tab 1: Connection ──────────────────────────────────
        cf = tk.LabelFrame(tab1, text=" MT5 Account ",
                           bg=DARK, fg=GREEN,
                           font=("Consolas", 11, "bold"), bd=1, relief="solid")
        cf.pack(fill="x", padx=20, pady=15)

        self.login_var  = tk.StringVar(value="12345678")
        self.pass_var   = tk.StringVar(value="")
        self.server_var = tk.StringVar(value="ICMarketsSC-Demo")

        for row, (lbl, var, show) in enumerate([
            ("Login Number:", self.login_var,  ""),
            ("Password:",     self.pass_var,   "*"),
            ("Server:",       self.server_var, ""),
        ]):
            tk.Label(cf, text=lbl, bg=DARK, fg=WHITE,
                     font=("Consolas", 10)).grid(row=row, column=0,
                     padx=15, pady=8, sticky="e")
            tk.Entry(cf, textvariable=var, width=30, bg=CARD, fg=WHITE,
                     insertbackground=WHITE, font=("Consolas", 10),
                     show=show, bd=0, highlightthickness=1,
                     highlightcolor=BLUE).grid(row=row, column=1,
                     padx=15, pady=8, sticky="w")

        bf = tk.Frame(cf, bg=DARK)
        bf.grid(row=3, column=0, columnspan=2, pady=10)
        self._btn(bf, "Connect MT5", GREEN, self._connect_mt5).pack(side="left", padx=5)
        self._btn(bf, "Demo Mode",   BLUE,  self._connect_demo).pack(side="left", padx=5)
        self._btn(bf, "Disconnect",  RED,   self._disconnect).pack(side="left", padx=5)

        self.acc_label = tk.Label(tab1, text="", bg=DARK, fg=BLUE,
                                  font=("Consolas", 11))
        self.acc_label.pack(pady=5)

        # ── Tab 2: Settings ────────────────────────────────────
        sf = tk.LabelFrame(tab2, text=" Trading Settings ",
                           bg=DARK, fg=GREEN,
                           font=("Consolas", 11, "bold"), bd=1)
        sf.pack(fill="x", padx=20, pady=15)

        self.symbol_var     = tk.StringVar(value="EURUSD")
        self.tf_var         = tk.StringVar(value="H1")
        self.lot_var        = tk.StringVar(value="0.01")
        self.sl_var         = tk.StringVar(value="20")
        self.tp_var         = tk.StringVar(value="40")
        self.interval_var   = tk.StringVar(value="60")
        self.auto_trade_var = tk.BooleanVar(value=False)

        rows = [
            ("Pair:",               self.symbol_var,   "EURUSD",        None),
            ("Timeframe:",          self.tf_var,        None,   ["M1","M5","M15","M30","H1","H4"]),
            ("Lot Size:",           self.lot_var,       "0.01",          None),
            ("Stop Loss (Pips):",   self.sl_var,        "20",            None),
            ("Take Profit (Pips):", self.tp_var,        "40",            None),
            ("Check Interval (s):", self.interval_var,  "60",            None),
        ]
        for i, (lbl, var, default, options) in enumerate(rows):
            r, c = divmod(i, 2)
            tk.Label(sf, text=lbl, bg=DARK, fg=WHITE,
                     font=("Consolas", 9)).grid(row=r, column=c*2,
                     padx=12, pady=6, sticky="e")
            if options:
                w = ttk.Combobox(sf, textvariable=var, values=options,
                                 width=12, state="readonly")
            else:
                w = tk.Entry(sf, textvariable=var, width=14, bg=CARD,
                             fg=WHITE, insertbackground=WHITE,
                             font=("Consolas", 10), bd=0,
                             highlightthickness=1, highlightcolor=BLUE)
            w.grid(row=r, column=c*2+1, padx=12, pady=6, sticky="w")

        af = tk.Frame(sf, bg=DARK)
        af.grid(row=4, column=0, columnspan=4, pady=10)
        tk.Checkbutton(af, text="Enable Auto Trading (Real Money Risk!)",
                       variable=self.auto_trade_var, bg=DARK, fg=RED,
                       selectcolor=CARD, font=("Consolas", 10, "bold"),
                       activebackground=DARK).pack()
        tk.Label(af, text="WARNING: Auto trading puts real money at risk!",
                 bg=DARK, fg=RED, font=("Consolas", 8)).pack()

        tf2 = tk.Frame(tab2, bg=DARK)
        tf2.pack(pady=15)
        self._btn(tf2, "Start Bot",     GREEN,     self._start_bot, 14).pack(side="left", padx=8)
        self._btn(tf2, "Stop Bot",      RED,       self._stop_bot,  14).pack(side="left", padx=8)
        self._btn(tf2, "Check Once",    BLUE,      self._check_once,14).pack(side="left", padx=8)
        self._btn(tf2, "Close All Trades","#ff6b35",self._close_all,14).pack(side="left", padx=8)

        # ── Tab 3: Signal Log ──────────────────────────────────
        sf2 = tk.Frame(tab3, bg=DARK)
        sf2.pack(fill="x", padx=15, pady=10)

        self.signal_display = tk.Label(sf2, text="Waiting for signal...",
                                       bg=CARD, fg=WHITE,
                                       font=("Consolas", 20, "bold"),
                                       width=18, height=3, relief="flat")
        self.signal_display.pack(side="left", padx=10)

        self.score_display = tk.Label(sf2, text="BUY:  0\nSELL: 0\nConf: 0%",
                                      bg=CARD, fg=GRAY,
                                      font=("Consolas", 11), width=16,
                                      height=3, relief="flat", justify="left")
        self.score_display.pack(side="left", padx=10)

        lf = tk.LabelFrame(tab3, text=" Log ", bg=DARK, fg=GREEN,
                           font=("Consolas", 10, "bold"), bd=1)
        lf.pack(fill="both", expand=True, padx=15, pady=5)

        self.log_box = scrolledtext.ScrolledText(
            lf, height=18, bg="#0a0f14", fg=WHITE,
            font=("Consolas", 9), insertbackground=WHITE,
            state="disabled", wrap="word", bd=0, relief="flat")
        self.log_box.pack(fill="both", expand=True, padx=5, pady=5)

        self._btn(tab3, "Clear Log", GRAY, self._clear_log).pack(pady=5)

    def _btn(self, parent, text, color, cmd, fontsize=10):
        fg = "#000000" if color in ["#00ff88", "#58a6ff"] else "#ffffff"
        return tk.Button(parent, text=text, command=cmd,
                         bg=color, fg=fg,
                         font=("Consolas", fontsize, "bold"),
                         relief="flat", padx=12, pady=6,
                         cursor="hand2", activebackground=color)

    def _connect_mt5(self):
        if not MT5_AVAILABLE:
            messagebox.showerror("Error", "MT5 not installed!\nRun: pip install MetaTrader5")
            return
        ok, msg = self.mt5_mgr.connect(
            self.login_var.get(), self.pass_var.get(), self.server_var.get())
        if ok:
            self.connected = True; self.demo_mode = False
            self.status_label.config(text="● LIVE", fg="#00ff88")
            self.acc_label.config(text=msg)
            self._log(f"Connected: {msg}")
        else:
            self._log(f"ERROR: {msg}")
            messagebox.showerror("Connection Failed", msg)

    def _connect_demo(self):
        self.connected = True; self.demo_mode = True
        self.status_label.config(text="● DEMO", fg="#ffd700")
        self.acc_label.config(text="Demo Mode — No real money involved")
        self._log("Demo Mode active — no real trades will be placed")

    def _disconnect(self):
        self._stop_bot()
        if MT5_AVAILABLE and not self.demo_mode:
            self.mt5_mgr.disconnect()
        self.connected = False
        self.status_label.config(text="● OFFLINE", fg="#ff4757")
        self.acc_label.config(text="")
        self._log("Disconnected")

    def _get_candles(self):
        symbol = self.symbol_var.get()
        if self.demo_mode:
            return self.demo_gen.get_demo_candles(symbol)
        return self.mt5_mgr.get_candles(symbol, self.tf_var.get())

    def _check_once(self):
        if not self.connected:
            messagebox.showwarning("Warning", "Please connect first!")
            return
        threading.Thread(target=self._analyze, daemon=True).start()

    def _analyze(self):
        data = self._get_candles()
        if not data:
            self._log("ERROR: No data received"); return
        opens, highs, lows, closes, volumes = data
        symbol = self.symbol_var.get()
        result = self.engine.get_final_signal(opens, highs, lows, closes, volumes)
        self.root.after(0, self._update_display, result)
        self._log(f"\n{'─'*50}")
        self._log(f"{datetime.now().strftime('%H:%M:%S')} | {symbol} | {self.tf_var.get()}")
        self._log(f"Signal: {result['signal']} | Confidence: {result['confidence']}%")
        for r in result["reasons"]:
            self._log(f"  {r}")
        if self.auto_trade_var.get() and not self.demo_mode:
            sig = result["signal"]
            if ("BUY" in sig or "SELL" in sig) and result["confidence"] >= 60:
                ok, msg = self.mt5_mgr.place_order(
                    symbol, sig, float(self.lot_var.get()),
                    int(self.sl_var.get()), int(self.tp_var.get()))
                self._log(f"Trade: {msg}")
            else:
                self._log(f"Low confidence ({result['confidence']}%) — trade skipped")

    def _update_display(self, result):
        colors = {
            "BUY":       "#00ff88",
            "SELL":      "#ff4757",
            "WEAK BUY":  "#ffd700",
            "WEAK SELL": "#ffd700",
            "WAIT":      "#8b949e",
        }
        sig   = result["signal"]
        color = colors.get(sig, "#ffffff")
        self.signal_display.config(text=sig, fg=color)
        self.score_display.config(
            text=f"BUY:  {result['buy_score']}/10\n"
                 f"SELL: {result['sell_score']}/10\n"
                 f"Conf: {result['confidence']}%")

    def _bot_loop(self):
        while self.running:
            self._analyze()
            for _ in range(int(self.interval_var.get())):
                if not self.running: break
                time.sleep(1)

    def _start_bot(self):
        if not self.connected:
            messagebox.showwarning("Warning", "Please connect first!"); return
        if self.running: return
        self.running = True
        self._log(f"Bot started — checking every {self.interval_var.get()} seconds")
        threading.Thread(target=self._bot_loop, daemon=True).start()

    def _stop_bot(self):
        self.running = False
        self._log("Bot stopped")

    def _close_all(self):
        if not self.connected or self.demo_mode:
            self._log("Demo Mode — no trades to close"); return
        self._log(self.mt5_mgr.close_all_trades(self.symbol_var.get()))

    def _log(self, msg):
        def _do():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.root.after(0, _do)

    def _clear_log(self):
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")


# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    root = tk.Tk()
    app  = ForexBotGUI(root)
    root.mainloop()
