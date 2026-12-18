import concurrent.futures
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any

CACHE_FILE = os.path.join(os.path.dirname(__file__), "market_cache.json")
CACHE_TTL_SECONDS = 900  # 15 minutes
CACHE_SCHEMA_VERSION = 2


def clean_float(val: Any, default: Optional[float] = 0.0) -> Optional[float]:
    """Safely converts a value to a finite float, returning default if None, NaN, Inf, or invalid."""
    if val is None:
        return default
    try:
        if isinstance(val, str):
            val = val.replace(",", "").strip()
            if not val or val in ("--", "N/A", "nan", "NaN"):
                return default
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except (ValueError, TypeError):
        return default


def is_valid_price(val: Any) -> bool:
    """Returns True only if val is a finite positive float > 0."""
    f = clean_float(val, 0.0)
    return f is not None and f > 0.0


def sanitize_for_json(obj: Any) -> Any:
    """Recursively converts all NaN and Inf float values in dicts/lists to None (JSON null)."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [sanitize_for_json(v) for v in obj]
    return obj

KNOWN_METADATA = {
    # Popular ETFs
    "IVV": {"name": "iShares Core S&P 500 ETF", "sector": "Large Cap Blend", "industry": "S&P 500 Index ETF", "quoteType": "ETF"},
    "VOO": {"name": "Vanguard S&P 500 ETF", "sector": "Large Cap Blend", "industry": "S&P 500 Index ETF", "quoteType": "ETF"},
    "SPY": {"name": "SPDR S&P 500 ETF Trust", "sector": "Large Cap Blend", "industry": "S&P 500 Index ETF", "quoteType": "ETF"},
    "VTI": {"name": "Vanguard Total Stock Market ETF", "sector": "Total Stock Market", "industry": "Broad Market ETF", "quoteType": "ETF"},
    "QQQ": {"name": "Invesco QQQ Trust", "sector": "Technology", "industry": "Large Cap Growth ETF", "quoteType": "ETF"},
    "FNCL": {"name": "Fidelity MSCI Financials ETF", "sector": "Financials", "industry": "Financials ETF", "quoteType": "ETF"},
    "FTEC": {"name": "Fidelity MSCI Info Tech ETF", "sector": "Technology", "industry": "Technology ETF", "quoteType": "ETF"},
    "SCHD": {"name": "Schwab U.S. Dividend Equity ETF", "sector": "Large Value", "industry": "Dividend ETF", "quoteType": "ETF"},
    "VUG": {"name": "Vanguard Growth ETF", "sector": "Large Cap Growth", "industry": "Growth Index ETF", "quoteType": "ETF"},
    "VTV": {"name": "Vanguard Value ETF", "sector": "Large Cap Value", "industry": "Value Index ETF", "quoteType": "ETF"},
    "IWM": {"name": "iShares Russell 2000 ETF", "sector": "Small Cap Blend", "industry": "Small Cap ETF", "quoteType": "ETF"},
    "VXUS": {"name": "Vanguard Total International Stock ETF", "sector": "International Blend", "industry": "Foreign Large Cap ETF", "quoteType": "ETF"},
    "BND": {"name": "Vanguard Total Bond Market ETF", "sector": "Fixed Income", "industry": "Total Bond Market ETF", "quoteType": "ETF"},
    "AGG": {"name": "iShares Core U.S. Aggregate Bond ETF", "sector": "Fixed Income", "industry": "Core Bond ETF", "quoteType": "ETF"},

    # Popular Mutual Funds
    "FZROX": {"name": "Fidelity ZERO Total Market Index", "sector": "Total Stock Market", "industry": "Broad Market Fund", "quoteType": "MUTUALFUND"},
    "FXAIX": {"name": "Fidelity 500 Index Fund", "sector": "Large Cap Blend", "industry": "S&P 500 Index Fund", "quoteType": "MUTUALFUND"},
    "FNILX": {"name": "Fidelity ZERO Large Cap Index", "sector": "Large Cap Blend", "industry": "Large Cap Index Fund", "quoteType": "MUTUALFUND"},
    "FSKAX": {"name": "Fidelity Total Market Index Fund", "sector": "Total Stock Market", "industry": "Broad Market Fund", "quoteType": "MUTUALFUND"},
    "VFIAX": {"name": "Vanguard 500 Index Fund Admiral", "sector": "Large Cap Blend", "industry": "S&P 500 Index Fund", "quoteType": "MUTUALFUND"},
    "VTSAX": {"name": "Vanguard Total Stock Market Index Fund", "sector": "Total Stock Market", "industry": "Broad Market Fund", "quoteType": "MUTUALFUND"},
    "VBTLX": {"name": "Vanguard Total Bond Market Index Fund", "sector": "Fixed Income", "industry": "Total Bond Fund", "quoteType": "MUTUALFUND"},

    # Core Stock Holdings
    "AAL": {"name": "American Airlines Group", "sector": "Industrials", "industry": "Airlines", "quoteType": "EQUITY"},
    "AMAT": {"name": "Applied Materials Inc.", "sector": "Technology", "industry": "Semiconductor Equipment", "quoteType": "EQUITY"},
    "AMD": {"name": "Advanced Micro Devices", "sector": "Technology", "industry": "Semiconductors", "quoteType": "EQUITY"},
    "DVN": {"name": "Devon Energy Corp.", "sector": "Energy", "industry": "Oil & Gas E&P", "quoteType": "EQUITY"},
    "KO": {"name": "The Coca-Cola Company", "sector": "Consumer Defensive", "industry": "Beverages", "quoteType": "EQUITY"},
    "ACLS": {"name": "Axcelis Technologies", "sector": "Technology", "industry": "Semiconductor Equipment", "quoteType": "EQUITY"},
    "ASML": {"name": "ASML Holding NV", "sector": "Technology", "industry": "Semiconductor Lithography", "quoteType": "EQUITY"},
    "AMZN": {"name": "Amazon.com Inc.", "sector": "Consumer Cyclical", "industry": "Internet Retail & Cloud", "quoteType": "EQUITY"},
    "GOOG": {"name": "Alphabet Inc.", "sector": "Communication Services", "industry": "Internet Content & Info", "quoteType": "EQUITY"},
    "AAPL": {"name": "Apple Inc.", "sector": "Technology", "industry": "Consumer Electronics", "quoteType": "EQUITY"},
    "MSFT": {"name": "Microsoft Corporation", "sector": "Technology", "industry": "Software - Infrastructure", "quoteType": "EQUITY"},
    "NVDA": {"name": "NVIDIA Corporation", "sector": "Technology", "industry": "Semiconductors", "quoteType": "EQUITY"},
    "TSLA": {"name": "Tesla, Inc.", "sector": "Consumer Cyclical", "industry": "Auto Manufacturers", "quoteType": "EQUITY"},
}


class MarketService:
    def __init__(self):
        self._cache = self._load_cache()

    def _load_cache(self) -> Dict[str, dict]:
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return sanitize_for_json(data) if isinstance(data, dict) else {}
            except Exception as e:
                print(f"[MarketService] Error loading cache: {e}")
        return {}

    def _save_cache(self):
        try:
            sanitized = sanitize_for_json(self._cache)
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(sanitized, f, indent=2, allow_nan=False)
        except Exception as e:
            print(f"[MarketService] Error saving cache: {e}")

    def _deduce_fund_metadata(self, name: str, quote_type: str) -> tuple:
        n = (name or "").lower()
        suffix = "ETF" if quote_type == "ETF" else "Fund"
        if "s&p 500" in n or "500 index" in n or "sp 500" in n:
            return "Large Cap Blend", f"S&P 500 Index {suffix}"
        if "total market" in n or "total stock" in n or "zero total" in n:
            return "Total Stock Market", f"Broad Market {suffix}"
        if "nasdaq" in n or "qqq" in n or "tech" in n or "info tech" in n:
            return "Technology", f"Technology {suffix}"
        if "financial" in n:
            return "Financials", f"Financials {suffix}"
        if "dividend" in n:
            return "Large Cap Value", f"Dividend {suffix}"
        if "growth" in n:
            return "Large Cap Growth", f"Growth {suffix}"
        if "value" in n:
            return "Large Cap Value", f"Value {suffix}"
        if "health" in n:
            return "Healthcare", f"Healthcare {suffix}"
        if "energy" in n:
            return "Energy", f"Energy {suffix}"
        if "small cap" in n or "russell 2000" in n:
            return "Small Cap Blend", f"Small Cap {suffix}"
        if "international" in n or "foreign" in n or "emerging" in n or "global" in n:
            return "International Blend", f"International {suffix}"
        if "bond" in n or "treasury" in n or "fixed income" in n:
            return "Fixed Income", f"Bond {suffix}"
        if "real estate" in n or "reit" in n:
            return "Real Estate", f"Real Estate {suffix}"
        if quote_type == "ETF":
            return "Large Cap Blend", "Index ETF"
        if quote_type == "MUTUALFUND":
            return "Large Cap Blend", "Index Fund"
        return "Other", "Other"

    def _fetch_search_metadata(self, symbol: str) -> dict:
        try:
            url = f"https://query1.finance.yahoo.com/v1/finance/search?q={symbol}&quotesCount=1"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                quotes = data.get("quotes", [])
                if quotes:
                    q = quotes[0]
                    return {
                        "name": q.get("shortname") or q.get("longname"),
                        "sector": q.get("sector") or q.get("sectorDisp"),
                        "industry": q.get("industry") or q.get("industryDisp"),
                        "quoteType": q.get("quoteType"),
                    }
        except Exception as e:
            print(f"[MarketService] Search metadata fallback skipped for {symbol}: {e}")
        return {}

    def _fetch_symbol_data(self, sym: str, now: float) -> Optional[dict]:
        try:
            import yfinance as yf
            ticker = yf.Ticker(sym)
            price = 0.0
            prev_close = 0.0
            fifty_two_high = 0.0
            fifty_two_low = 0.0
            name = sym
            pe_ratio = None
            forward_pe_ratio = None
            ytd_return = None
            one_year_return = None
            five_year_return = None
            quote_type = "EQUITY"

            # Tier 1: fast_info (fast, light endpoint, rarely blocked on cloud datacenter IPs)
            try:
                fi = ticker.fast_info
                price = clean_float(getattr(fi, "last_price", None) or getattr(fi, "lastPrice", None), 0.0) or 0.0
                prev_close = clean_float(
                    getattr(fi, "regular_market_previous_close", None)
                    or getattr(fi, "regularMarketPreviousClose", None)
                    or getattr(fi, "previous_close", None)
                    or getattr(fi, "previousClose", None),
                    price
                ) or price
                fifty_two_high = clean_float(getattr(fi, "year_high", None) or getattr(fi, "yearHigh", None), 0.0) or 0.0
                fifty_two_low = clean_float(getattr(fi, "year_low", None) or getattr(fi, "yearLow", None), 0.0) or 0.0
                raw_quote_type = getattr(fi, "quote_type", None) or getattr(fi, "quoteType", "EQUITY")
                if raw_quote_type:
                    quote_type = raw_quote_type
            except Exception as e:
                print(f"[MarketService] fast_info skipped for {sym}: {e}")

            # Tier 2: 5-year daily history (YTD, 1Y, 5Y total returns + fallback price/52-wk bounds)
            try:
                hist = ticker.history(period="5y", interval="1d", auto_adjust=True)
                if not hist.empty:
                    closes = hist["Close"].dropna()
                    if not closes.empty:
                        latest_close = clean_float(closes.iloc[-1], 0.0) or 0.0
                        latest_dt = closes.index[-1]
                        first_dt = closes.index[0]

                        if not is_valid_price(price) and is_valid_price(latest_close):
                            price = latest_close
                            prev = clean_float(closes.iloc[-2], price) if len(closes) > 1 else price
                            prev_close = prev if is_valid_price(prev) else price

                        # YTD return: compare against last trading day of prior year
                        prev_year = closes[closes.index.year < latest_dt.year]
                        if not prev_year.empty:
                            ytd_base = clean_float(prev_year.iloc[-1], 0.0) or 0.0
                            if ytd_base > 0 and latest_close > 0:
                                ytd_return = ((latest_close / ytd_base) - 1.0) * 100.0

                        # 1Y return: require at least ~350 days of history
                        if (latest_dt - first_dt).days >= 350:
                            cutoff_1y = latest_dt - timedelta(days=365)
                            prior_1y = closes[closes.index <= cutoff_1y]
                            if not prior_1y.empty:
                                base_1y = clean_float(prior_1y.iloc[-1], 0.0) or 0.0
                                if base_1y > 0 and latest_close > 0:
                                    one_year_return = ((latest_close / base_1y) - 1.0) * 100.0

                        # 5Y cumulative return: require at least ~1750 days (~4.8 years) of history
                        if (latest_dt - first_dt).days >= 1750:
                            base_5y = clean_float(closes.iloc[0], 0.0) or 0.0
                            if base_5y > 0 and latest_close > 0:
                                five_year_return = ((latest_close / base_5y) - 1.0) * 100.0

                    # Fallback 52-wk bounds from last ~252 trading days if fast_info missed them
                    recent_year = hist.tail(252)
                    if not is_valid_price(fifty_two_high) and "High" in recent_year:
                        h = clean_float(recent_year["High"].max(), 0.0)
                        if is_valid_price(h):
                            fifty_two_high = h
                    if not is_valid_price(fifty_two_low) and "Low" in recent_year:
                        l = clean_float(recent_year["Low"].min(), 0.0)
                        if is_valid_price(l):
                            fifty_two_low = l
            except Exception as e:
                print(f"[MarketService] history fallback skipped for {sym}: {e}")

            # Tier 3: metadata enrichment (ticker.info -> search API -> fund deduction -> known registry)
            known = KNOWN_METADATA.get(sym)
            name = known["name"] if known else sym
            sector = known["sector"] if known else None
            industry = known["industry"] if known else None

            try:
                info = ticker.info or {}
                raw_name = info.get("shortName") or info.get("longName")
                if raw_name:
                    name = raw_name
                pe_ratio = clean_float(info.get("trailingPE"), None)
                forward_pe_ratio = clean_float(info.get("forwardPE"), None)

                if ytd_return is None:
                    ytd_return = clean_float(info.get("ytdReturn"), None)
                if one_year_return is None:
                    one_year_return = clean_float(info.get("fiftyTwoWeekChangePercent"), None)

                raw_sector = info.get("sector") or info.get("category")
                raw_industry = info.get("industry") or info.get("fundFamily")

                if raw_sector and str(raw_sector).upper() not in ("ETF", "OTHER", "MUTUALFUND"):
                    sector = raw_sector
                if raw_industry and str(raw_industry).upper() not in ("ETF", "OTHER", "MUTUALFUND"):
                    industry = raw_industry

                if not is_valid_price(price):
                    info_price = clean_float(
                        info.get("currentPrice")
                        or info.get("regularMarketPrice")
                        or info.get("navPrice")
                        or info.get("previousClose"),
                        0.0
                    )
                    if is_valid_price(info_price):
                        price = info_price
                if not is_valid_price(prev_close) or prev_close == price:
                    info_prev = clean_float(
                        info.get("regularMarketPreviousClose")
                        or info.get("previousClose"),
                        0.0
                    )
                    if is_valid_price(info_prev):
                        prev_close = info_prev
                if not is_valid_price(fifty_two_high):
                    info_high = clean_float(info.get("fiftyTwoWeekHigh"), 0.0)
                    if is_valid_price(info_high):
                        fifty_two_high = info_high
                if not is_valid_price(fifty_two_low):
                    info_low = clean_float(info.get("fiftyTwoWeekLow"), 0.0)
                    if is_valid_price(info_low):
                        fifty_two_low = info_low
            except Exception:
                pass

            # If sector or industry still missing (happens when cloud datacenters are blocked by Yahoo bot checks):
            if not sector or not industry or sector in ("Other", "ETF", "Mutual Fund"):
                search_meta = self._fetch_search_metadata(sym)
                if search_meta.get("name") and (not name or name == sym):
                    name = search_meta["name"]
                if search_meta.get("sector"):
                    sector = search_meta["sector"]
                if search_meta.get("industry"):
                    industry = search_meta["industry"]
                if search_meta.get("quoteType"):
                    quote_type = search_meta["quoteType"]

            # If ETF or Mutual Fund without specific sector/industry, deduce from fund name
            if not sector or not industry or sector in ("Other", "ETF", "Mutual Fund"):
                if quote_type in ("ETF", "MUTUALFUND") or (known and known.get("quoteType") in ("ETF", "MUTUALFUND")):
                    fund_sec, fund_ind = self._deduce_fund_metadata(name, quote_type)
                    if not sector or sector in ("Other", "ETF", "Mutual Fund"):
                        sector = fund_sec
                    if not industry or industry in ("Other", "ETF", "Mutual Fund", sector):
                        industry = fund_ind

            # Final fallback guarantees: non-empty, non-duplicate
            if not sector or sector == "Other":
                sector = "Equities" if quote_type == "EQUITY" else ("Large Cap Blend" if quote_type == "ETF" else "Mutual Funds")
            if not industry or industry in ("Other", sector):
                industry = "General Equity" if quote_type == "EQUITY" else ("Index ETF" if quote_type == "ETF" else "Index Fund")

            # Fallback bounds if 52-week data is still zero/invalid
            if not is_valid_price(fifty_two_high) and is_valid_price(price):
                fifty_two_high = price * 1.05
            if not is_valid_price(fifty_two_low) and is_valid_price(price):
                fifty_two_low = price * 0.95

            # STRICT GUARD: Never return or cache a 0.0 or invalid price!
            if not is_valid_price(price):
                print(f"[MarketService] Warning: Could not resolve valid price for {sym}")
                return None

            if not is_valid_price(prev_close):
                prev_close = price

            change = price - prev_close
            change_pct = ((change / prev_close) * 100) if prev_close > 0 else 0.0

            safe_price = round(float(price), 4)
            safe_change = round(clean_float(change, 0.0) or 0.0, 4)
            safe_change_pct = round(clean_float(change_pct, 0.0) or 0.0, 2)
            safe_high = round(clean_float(fifty_two_high, price) or price, 4)
            safe_low = round(clean_float(fifty_two_low, price) or price, 4)
            safe_pe = round(float(pe_ratio), 2) if pe_ratio is not None else None
            safe_fwd_pe = round(float(forward_pe_ratio), 2) if forward_pe_ratio is not None else None
            safe_ytd = round(float(ytd_return), 2) if ytd_return is not None else None
            safe_1y = round(float(one_year_return), 2) if one_year_return is not None else None
            safe_5y = round(float(five_year_return), 2) if five_year_return is not None else None

            quote_data = {
                "symbol": sym,
                "name": str(name),
                "price": safe_price,
                "change": safe_change,
                "changePercent": safe_change_pct,
                "fiftyTwoWeekHigh": safe_high,
                "fiftyTwoWeekLow": safe_low,
                "peRatio": safe_pe,
                "forwardPeRatio": safe_fwd_pe,
                "ytdReturn": safe_ytd,
                "oneYearReturn": safe_1y,
                "fiveYearReturn": safe_5y,
                "sector": str(sector),
                "industry": str(industry),
                "quoteType": str(quote_type).upper(),
                "lastUpdated": datetime.now(timezone.utc).isoformat(),
                "_cached_at": now,
                "_schema": CACHE_SCHEMA_VERSION,
                "isStale": False,
            }

            return sanitize_for_json(quote_data)

        except Exception as e:
            print(f"[MarketService] Error fetching {sym}: {e}")
            return None

    def _fetch_cnbc_pe_batch(self, symbols: List[str]) -> Dict[str, dict]:
        """Batch-fetches Trailing P/E and Forward P/E from CNBC's open quote service when Yahoo quoteSummary returns 401."""
        out: Dict[str, dict] = {}
        if not symbols:
            return out
        # Map Yahoo symbols (e.g. BRK-B) -> CNBC format (BRK.B)
        cnbc_to_orig = {sym.replace("-", "."): sym for sym in symbols}
        cnbc_syms = list(cnbc_to_orig.keys())

        for i in range(0, len(cnbc_syms), 30):
            chunk = cnbc_syms[i:i + 30]
            try:
                joined = urllib.parse.quote("|".join(chunk))
                url = (
                    "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
                    f"?symbols={joined}&requestMethod=itv&noform=1&exthrs=1&output=json"
                )
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
                )
                with urllib.request.urlopen(req, timeout=6) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    quotes = data.get("FormattedQuoteResult", {}).get("FormattedQuote", [])
                    if isinstance(quotes, dict):
                        quotes = [quotes]
                    for q in quotes:
                        cnbc_sym = (q.get("symbol") or "").upper()
                        orig_sym = cnbc_to_orig.get(cnbc_sym) or cnbc_sym
                        pe = clean_float(q.get("pe"), None)
                        fpe = clean_float(q.get("fpe"), None)
                        out[orig_sym] = {
                            "pe": round(pe, 2) if pe is not None and pe > 0 else None,
                            "fpe": round(fpe, 2) if fpe is not None and fpe > 0 else None,
                            "name": q.get("shortName") or q.get("name"),
                        }
            except Exception as e:
                print(f"[MarketService] CNBC batch fallback error: {e}")
        return out

    def _fetch_etf_pe_fallback(self, sym: str) -> Optional[float]:
        """Fetches ETF Trailing P/E from StockAnalysis when Yahoo quoteSummary is blocked in cloud environments."""
        try:
            url = f"https://stockanalysis.com/etf/{sym.lower()}/"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
                m = re.search(r"PE Ratio</td>\s*<td[^>]*>\s*([0-9,]+\.?[0-9]*)", html)
                if m:
                    pe = clean_float(m.group(1), None)
                    if pe is not None and pe > 0:
                        return round(pe, 2)
        except Exception as e:
            print(f"[MarketService] ETF P/E fallback skipped for {sym}: {e}")
        return None

    def _fetch_ttm_eps_pe_fallback(self, sym: str, price: float) -> Optional[float]:
        """Computes Trailing P/E from Yahoo fundamentals-timeseries TTM Diluted EPS if quoteSummary returned 401."""
        if not is_valid_price(price):
            return None
        try:
            p2 = int(time.time())
            p1 = p2 - (86400 * 500)
            url = (
                f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/{sym}"
                f"?type=trailingDilutedEPS&period1={p1}&period2={p2}"
            )
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                res_list = data.get("timeseries", {}).get("result", [])
                if res_list:
                    eps_entries = res_list[0].get("trailingDilutedEPS", [])
                    for entry in reversed(eps_entries):
                        raw_eps = clean_float((entry.get("reportedValue") or {}).get("raw"), None)
                        if raw_eps is not None and raw_eps > 0:
                            return round(price / raw_eps, 2)
        except Exception as e:
            print(f"[MarketService] TTM EPS fallback skipped for {sym}: {e}")
        return None

    def get_single_quote(self, symbol: str, force_refresh: bool = False) -> Optional[dict]:
        quotes = self.get_batch_quotes([symbol], force_refresh=force_refresh)
        return quotes.get(symbol.upper())

    def get_batch_quotes(self, symbols: List[str], force_refresh: bool = False) -> Dict[str, dict]:
        now = time.time()
        results: Dict[str, dict] = {}
        symbols_to_fetch: List[str] = []

        normalized = [s.strip().upper() for s in symbols if s.strip()]

        for sym in normalized:
            cached = self._cache.get(sym)
            has_extended_fields = (
                cached is not None
                and cached.get("_schema") == CACHE_SCHEMA_VERSION
                and "ytdReturn" in cached
                and "forwardPeRatio" in cached
            )
            if not force_refresh and cached and has_extended_fields:
                cached_time = cached.get("_cached_at", 0)
                if (now - cached_time) < CACHE_TTL_SECONDS:
                    results[sym] = cached
                    continue
            symbols_to_fetch.append(sym)

        if not symbols_to_fetch:
            return results

        print(f"[MarketService] Fetching {len(symbols_to_fetch)} symbols in parallel from yfinance: {symbols_to_fetch}")

        max_workers = min(5, len(symbols_to_fetch))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_sym = {
                executor.submit(self._fetch_symbol_data, sym, now): sym
                for sym in symbols_to_fetch
            }
            for future in concurrent.futures.as_completed(future_to_sym):
                sym = future_to_sym[future]
                try:
                    quote_data = future.result()
                    if quote_data:
                        results[sym] = quote_data
                        self._cache[sym] = quote_data
                    elif sym in self._cache and is_valid_price(self._cache[sym].get("price")):
                        stale_entry = sanitize_for_json(dict(self._cache[sym]))
                        stale_entry["isStale"] = True
                        results[sym] = stale_entry
                except Exception as e:
                    print(f"[MarketService] Worker exception for {sym}: {e}")
                    if sym in self._cache and is_valid_price(self._cache[sym].get("price")):
                        stale_entry = sanitize_for_json(dict(self._cache[sym]))
                        stale_entry["isStale"] = True
                        results[sym] = stale_entry

        # P/E & Forward P/E Cloud Resilience Fallback (when Yahoo quoteSummary returns 401 Unauthorized)
        needs_pe_syms = [
            sym for sym in symbols_to_fetch
            if sym in results
            and not results[sym].get("isStale")
            and results[sym].get("quoteType") != "MUTUALFUND"
            and (results[sym].get("peRatio") is None or results[sym].get("forwardPeRatio") is None)
        ]

        if needs_pe_syms:
            cnbc_data = self._fetch_cnbc_pe_batch(needs_pe_syms)
            still_missing_pe: List[str] = []

            for sym in needs_pe_syms:
                q = results[sym]
                c = cnbc_data.get(sym)
                if c:
                    if q.get("peRatio") is None and c.get("pe") is not None:
                        q["peRatio"] = c["pe"]
                    if q.get("forwardPeRatio") is None and c.get("fpe") is not None:
                        q["forwardPeRatio"] = c["fpe"]
                    if (not q.get("name") or q.get("name") == sym) and c.get("name"):
                        q["name"] = str(c["name"])
                if q.get("peRatio") is None:
                    still_missing_pe.append(sym)

            if still_missing_pe:
                def _fill_missing_pe(s: str):
                    entry = results[s]
                    if entry.get("quoteType") == "ETF":
                        pe = self._fetch_etf_pe_fallback(s)
                        if pe is not None:
                            entry["peRatio"] = pe
                    elif entry.get("quoteType") == "EQUITY":
                        pe = self._fetch_ttm_eps_pe_fallback(s, entry.get("price", 0.0))
                        if pe is not None:
                            entry["peRatio"] = pe

                with concurrent.futures.ThreadPoolExecutor(max_workers=min(5, len(still_missing_pe))) as pe_exec:
                    list(pe_exec.map(_fill_missing_pe, still_missing_pe))

            for sym in needs_pe_syms:
                self._cache[sym] = sanitize_for_json(results[sym])

        self._save_cache()
        return sanitize_for_json(results)

    def get_all_cached(self) -> Dict[str, dict]:
        return self._cache


market_service = MarketService()
