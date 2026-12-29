#!/usr/bin/env python3
"""Fetch official TWSE/TPEx daily quotes and merge verified fundamentals."""
import csv, json, re, time, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
URLS = {
    "TWSE": "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
    "TPEx": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
}

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TaiwanStockResearch/2.0"})
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                return json.loads(response.read().decode("utf-8-sig"))
        except Exception as error:
            last_error = error
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
    raise last_error

def num(value):
    if value in (None, "", "-", "--", "X"):
        return None
    try:
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None

def first(record, *keys):
    return next((record[k] for k in keys if k in record and record[k] not in (None, "")), None)

def yes(value):
    return str(value).strip().lower() in ("true", "1", "yes", "是")

def iso_trade_date(value):
    """Normalize ROC dates such as 1151229 or 115/12/29 to YYYY-MM-DD."""
    if not value:
        return None
    s = str(value).strip().replace("/", "").replace("-", "")
    if len(s) == 7 and s.isdigit():
        return f"{int(s[:3]) + 1911:04d}-{s[3:5]}-{s[5:7]}"
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return None

def is_etf(code, name):
    # 00xx-series is a preliminary ETF screen; the official product master
    # should be added for a fully authoritative ETF/ETN classification.
    return bool(re.match(r"^00\d{2,}", code)) and "ETN" not in name.upper() and "指數投資證券" not in name

def load_fundamentals():
    path = DATA / "fundamentals.csv"
    result = {}
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                code = str(row.get("code", "")).strip()
                if code:
                    result[code] = row
    return result

def evaluate(row, fundamentals):
    get = lambda key: num(fundamentals.get(key))
    points, notes, coverage, strategy = 0, [], 0, "穩健"
    if row["asset_type"] == "個股":
        eps = get("eps_positive_years")
        roe = get("roe5")
        debt = get("debt_ratio")
        revenue = get("revenue_yoy")
        dividend = get("dividend_years")
        payout = get("payout")
        profit_ok = yes(fundamentals.get("profit_margin_positive"))
        eps_up = yes(fundamentals.get("eps_trend_up"))
        coverage = sum(v is not None for v in (eps, roe, debt, revenue, dividend, payout)) + int(bool(fundamentals.get("profit_margin_positive", ""))) + int(bool(fundamentals.get("eps_trend_up", "")))
        if eps is None: notes.append("缺近5年EPS")
        elif eps >= 4: points += 15
        if roe is None: notes.append("缺5年ROE")
        elif roe >= 15: points += 20
        elif roe >= 8: points += 12
        if debt is None: notes.append("缺負債比")
        elif debt <= 50: points += 10
        if profit_ok: points += 10
        else: notes.append("缺營益率趨勢")
        if eps_up: points += 15
        else: notes.append("缺EPS成長趨勢")
        if revenue is None: notes.append("缺營收年增率")
        elif revenue > 0: points += 10
        if dividend is None: notes.append("缺連續配息年數")
        elif dividend >= 10: points += 15
        elif dividend >= 5: points += 8
        if payout is not None and 60 <= payout <= 100: points += 5
        if roe is not None and roe >= 15 and revenue is not None and revenue > 0 and eps_up:
            strategy = "高度成長"
        elif dividend is not None and dividend >= 10 and roe is not None and roe >= 8:
            strategy = "配息穩定"
    else:
        size, volume, fee, premium, yield_rate, listed_years = (
            get("aum_billion"), get("avg_volume_lots"), get("fee_pct"),
            get("premium_pct"), get("distribution_yield"), get("listed_years")
        )
        beats_market = yes(fundamentals.get("beats_0050_2y"))
        diversified = yes(fundamentals.get("holdings_diversified"))
        coverage = sum(v is not None for v in (size, volume, fee, premium, yield_rate, listed_years)) + int(bool(fundamentals.get("beats_0050_2y", ""))) + int(bool(fundamentals.get("holdings_diversified", "")))
        for value, threshold, weight, higher, label in (
            (size, 20, 15, True, "規模"),
            (volume, 1000, 15, True, "日均量"),
            (fee, .5, 10, False, "費用率"),
            (premium, 1, 15, False, "折溢價"),
            (listed_years, 1, 10, True, "上市年數"),
        ):
            if value is None: notes.append("缺" + label)
            elif (value >= threshold if higher else value <= threshold): points += weight
        if beats_market: points += 15
        else: notes.append("缺近2年相對0050績效")
        if diversified: points += 10
        else: notes.append("缺持股分散度／商品集中度")
        if yield_rate is None: notes.append("缺配息率")
        elif 0 < yield_rate <= 10: points += 10
        elif yield_rate > 10: notes.append("配息率超過10%，檢查平準金")
        if yield_rate is not None and yield_rate >= 4:
            strategy = "配息穩定"
        elif beats_market:
            strategy = "高度成長"
    signal = "資料不足" if coverage == 0 else "列入觀察" if points >= 80 else "等待買點" if points >= 60 else "暫不列入"
    if coverage == 0:
        strategy = "待分類"
    if row["asset_type"] == "ETF" and get("premium_pct") is not None and get("premium_pct") > 3:
        signal = "暫不列入"
    return points, strategy, signal, notes, coverage

def normalize_record(record, market):
    if market == "TWSE":
        code = str(first(record, "Code", "證券代號") or "").strip()
        name = str(first(record, "Name", "證券名稱") or "").strip()
        close = num(first(record, "ClosingPrice", "收盤價"))
        change = num(first(record, "Change", "漲跌價差"))
        volume = num(first(record, "TradeVolume", "成交股數"))
    else:
        code = str(first(record, "SecuritiesCompanyCode", "公司代號", "證券代號") or "").strip()
        name = str(first(record, "CompanyName", "公司名稱", "證券名稱") or "").strip()
        close = num(first(record, "Close", "ClosingPrice", "收盤價"))
        change = num(first(record, "Change", "漲跌"))
        volume = num(first(record, "TradingShares", "TradeVolume", "成交股數"))
    if not code or not name or close is None or "權證" in name:
        return None
    fund = is_etf(code, name)
    if code.startswith("0") and not fund:
        return None
    trade_date = iso_trade_date(first(record, "Date", "資料日期", "日期"))
    return {
        "code": code, "name": name, "market": "上市" if market == "TWSE" else "上櫃",
        "asset_type": "ETF" if fund else "個股", "close": close, "change": change,
        "volume_lots": round(volume / 1000, 2) if volume is not None else None,
        "_trade_date": trade_date,
    }

def main():
    tz = timezone(timedelta(hours=8))
    now = datetime.now(tz)
    sources, errors, securities, market_dates = {}, [], [], {}
    for market, url in URLS.items():
        try:
            raw = fetch(url)
            if not isinstance(raw, list) or len(raw) < 100:
                raise ValueError(f"API 回傳格式或筆數異常：{len(raw) if isinstance(raw, list) else type(raw).__name__}")
            valid_count = 0
            local_dates = set()
            for record in raw:
                item = normalize_record(record, market)
                if item:
                    valid_count += 1
                    item_date = item.pop("_trade_date", None)
                    if item_date:
                        local_dates.add(item_date)
                        item["trade_date"] = item_date
                    securities.append(item)
            if valid_count < 100:
                raise ValueError(f"有效行情筆數過少：{valid_count}")
            if len(local_dates) != 1:
                raise ValueError(f"來源交易日期缺漏或不一致：{sorted(local_dates)}")
            market_dates[market] = next(iter(local_dates))
            sources[market] = {"ok": True, "rows": valid_count, "trade_date": market_dates[market], "url": url}
        except Exception as error:
            errors.append(f"{market}: {error}")
            sources[market] = {"ok": False, "error": str(error)}
    if errors:
        raise RuntimeError("至少一個市場資料來源失敗，保留上一版完整資料，不覆寫： " + "；".join(errors))
    if len(securities) < 500:
        raise RuntimeError(f"合併行情筆數異常（{len(securities)}），停止覆寫舊資料")
    if set(market_dates) != {"TWSE", "TPEx"}:
        raise RuntimeError("上市與上櫃行情未全部取得，保留上一版完整資料，不覆寫")
    if not market_dates:
        raise RuntimeError("兩個市場均未取得可辨識的交易日期，停止覆寫舊資料")
    trade_date = max(market_dates.values())
    date_mismatch = len(set(market_dates.values())) > 1
    fundamental_map = load_fundamentals()
    for row in securities:
        points, strategy, signal, notes, coverage = evaluate(row, fundamental_map.get(row["code"], {}))
        row.update(
            score=points, strategy=strategy, signal=signal, notes=notes,
            fundamental_coverage=f"{coverage}/8"
        )
    payload = {
        "ok": not errors and not date_mismatch, "trade_date": trade_date,
        "market_trade_dates": market_dates, "generated_at": now.isoformat(),
        "message": "；".join(errors) if errors else ("兩市場行情日期不同，請留意各來源日期：" + str(market_dates) if date_mismatch else "TWSE/TPEx 盤後行情更新完成"),
        "sources": sources, "securities": securities,
        "disclaimer": "官方行情快照；財務欄位需由 fundamentals.csv 補充，缺資料不代表公司品質差。",
    }
    output = DATA / "latest.json"
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(output)
    print(f"更新完成：{trade_date}，共 {len(securities)} 檔")

if __name__ == "__main__":
    main()
