"""Cache de premissas de renda e dados patrimoniais informados pela Bolsai."""
import json
import math
import os
import re
import sys
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "income.json"
BASE = "https://api.usebolsai.com/api/v1"

def now():
    return datetime.now(timezone.utc).isoformat()

def valid_number(value, minimum, maximum):
    return type(value) in (int, float) and math.isfinite(value) and minimum <= value <= maximum

def estimate(payload, ticker, today):
    if payload.get("ticker") != ticker:
        raise ValueError("ticker divergente")
    price, dy = payload.get("close_price"), payload.get("dividend_yield_ttm")
    if not valid_number(price, 0.01, 1000000) or not valid_number(dy, 0, 100):
        raise ValueError("preço ou DY inválido/fora do limite de revisão")
    reference = date.fromisoformat(payload["reference_date"])
    if reference > today:
        raise ValueError("data futura")
    # Zero pode representar ausência de cobertura; não assumir renda zero.
    if dy == 0:
        raise ValueError("DY zero: confirmar cobertura antes de preencher")
    monthly = Decimal(str(price)) * Decimal(str(dy)) / Decimal(1200)
    rounded = monthly.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded <= 0:
        raise ValueError("estimativa abaixo da precisão do simulador")
    return {"monthly_estimate": float(rounded), "dy_12m_pct": dy,
            "basis_price": price, "reference": reference.isoformat(),
            "fetched_at": now(), "source": "Bolsai - fundamentos de FII",
            "method": "dy_12m_average"}

def patrimonial(payload, ticker, today):
    if payload.get("ticker") != ticker:
        raise ValueError("ticker divergente")
    vp, pl = payload.get("book_value_per_share"), payload.get("net_asset_value")
    if not valid_number(vp, 0.01, 1000000) or not valid_number(pl, 0.01, 1e15):
        raise ValueError("dados patrimoniais indisponíveis")
    ref = date.fromisoformat(payload["reference_date"])
    if ref > today:
        raise ValueError("data futura")
    return {"book_value": vp, "net_assets": pl,
            "reference": ref.isoformat(), "fetched_at": now(),
            "source": "Bolsai - dados de fundamentos (CVM)"}

def collect(ticker, key, today):
    req = Request(f"{BASE}/fiis/{ticker}", headers={"X-API-Key": key,
                  "Accept": "application/json", "User-Agent": "Projeto-Renda-Futura"})
    with urlopen(req, timeout=25) as response:
        raw = response.read(1000001)
        remaining = response.headers.get("X-RateLimit-Remaining")
    if len(raw) > 1000000:
        raise ValueError("resposta excessiva")
    return json.loads(raw), (int(remaining) if remaining is not None and remaining.isdigit() else None)

def self_test():
    p = {"ticker": "TEST11", "close_price": 10, "dividend_yield_ttm": 12,
         "reference_date": "2026-01-31"}
    assert estimate(p, "TEST11", date(2026, 2, 1))["monthly_estimate"] == 0.10
    for changes in [{"ticker": "OTHER11"}, {"close_price": None},
                    {"dividend_yield_ttm": None}, {"dividend_yield_ttm": 0},
                    {"reference_date": "2026-12-31"}]:
        try:
            estimate({**p, **changes}, "TEST11", date(2026, 2, 1))
        except (ValueError, TypeError, KeyError):
            continue
        raise AssertionError("entrada inválida aceita")
    book = {**p, "book_value_per_share": 11, "net_asset_value": 100000}
    assert patrimonial(book, "TEST11", date(2026, 2, 1))["book_value"] == 11
    try:
        patrimonial({**book, "ticker": "OTHER11"}, "TEST11", date(2026, 2, 1))
    except ValueError:
        pass
    else:
        raise AssertionError("ticker patrimonial divergente aceito")
    print("Testes de cálculo e validação: OK")

def main():
    key = os.environ.get("BOLSAI_API_KEY", "").strip()
    if not key:
        print("Secret ausente.", file=sys.stderr)
        return 1
    tickers = list(dict.fromkeys(f["code"] for f in json.loads((ROOT / "funds.json").read_text(encoding="utf-8")) if re.fullmatch(r"[A-Z]{4}11", f["code"])))
    # Reserva 120 requisições para a coleta de cotações e demais usos.
    if not tickers or len(tickers) > 80:
        raise ValueError("Catálogo acima do limite de segurança da coleta")
    cache = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"estimates": {}}
    values = cache["estimates"]
    books = cache.setdefault("patrimonial", {})
    errors = []
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    day_utc = datetime.now(timezone.utc).date().isoformat()
    buckets = (values, books)
    def collected_today(ticker):
        return all(bucket.get(ticker, {}).get("fetched_at", "").startswith(day_utc)
                   for bucket in buckets)
    pending = [ticker for ticker in tickers if not collected_today(ticker)]
    print(f"Ativos já coletados hoje (UTC): {len(tickers) - len(pending)}/{len(tickers)}")
    if not pending:
        print("Coleta diária completa; nenhuma nova requisição necessária.")
    for ticker in pending:
        try:
            payload, remaining = collect(ticker, key, today)
            try:
                item = estimate(payload, ticker, today)
                if item["reference"] >= values.get(ticker, {}).get("reference", ""):
                    values[ticker] = item
                else:
                    errors.append(f"{ticker}: referência anterior ao cache")
            except (ValueError, TypeError, KeyError) as err:
                errors.append(f"{ticker}: rendimento {type(err).__name__}")
            try:
                item = patrimonial(payload, ticker, today)
                if item["reference"] >= books.get(ticker, {}).get("reference", ""):
                    books[ticker] = item
                else:
                    errors.append(f"{ticker}: referência patrimonial anterior ao cache")
            except (ValueError, TypeError, KeyError) as err:
                errors.append(f"{ticker}: patrimônio {type(err).__name__}")
            if remaining is not None and remaining <= 10 and ticker != pending[-1]:
                errors.append("Reserva de 10 requisições atingida; coleta parcial.")
                break
        except HTTPError as err:
            errors.append(f"{ticker}: HTTP {err.code}")
            if err.code in (401, 403, 429):
                break
        except Exception as err:
            errors.append(f"{ticker}: {type(err).__name__}")
    cache["estimates"] = {k: v for k, v in values.items() if k in tickers}
    cache["patrimonial"] = {k: v for k, v in books.items() if k in tickers}
    cache["last_attempt"] = now()
    cache["errors"] = errors
    if not errors:
        cache["last_success"] = now()
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(OUT)
    for err in errors:
        print(err, file=sys.stderr)
    print(f"Estimativas disponíveis: {len(cache['estimates'])}/{len(tickers)}")
    print(f"Dados patrimoniais disponíveis: {len(cache['patrimonial'])}/{len(tickers)}")
    return 1 if errors else 0

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        sys.exit(main())
