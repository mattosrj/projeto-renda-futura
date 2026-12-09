"""Atualiza apenas a cotação de fechamento usada pelo simulador."""
import json
import math
import os
import re
import sys
from datetime import datetime, timezone, date
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "market.json"
BASE = "https://api.usebolsai.com/api/v1"
SOURCE = "Bolsai / B3"
def now():
    return datetime.now(timezone.utc).isoformat()

def validate_quote(payload, ticker, today):
    if payload.get("ticker") != ticker:
        raise ValueError("ticker divergente")
    raw = payload.get("close")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw) or raw <= 0:
        raise ValueError("preço inválido")
    ref = date.fromisoformat(payload["trade_date"])
    if ref > today or ref.weekday() >= 5:
        raise ValueError("data de pregão inválida")
    return {"price": round(raw, 2), "reference": ref.isoformat(), "fetched_at": now(), "source": SOURCE}

def collect(ticker, key, today):
    url = f"{BASE}/stocks/{ticker}/quote"
    request = Request(url, headers={"X-API-Key": key, "Accept": "application/json", "User-Agent": "Projeto-Renda-Futura/1.7"})
    with urlopen(request, timeout=25) as response:
        raw = response.read(1000001)
        remaining = response.headers.get("X-RateLimit-Remaining")
    if len(raw) > 1000000:
        raise ValueError("resposta muito grande")
    return validate_quote(json.loads(raw), ticker, today), (int(remaining) if remaining is not None and remaining.isdigit() else None)

def main():
    key = os.environ.get("BOLSAI_API_KEY", "").strip()
    if not key:
        print("Secret BOLSAI_API_KEY ausente.", file=sys.stderr)
        return 1
    tickers = list(dict.fromkeys(f["code"] for f in json.loads((ROOT / "funds.json").read_text(encoding="utf-8")) if re.fullmatch(r"[A-Z]{4}11", f["code"])))
    if not tickers or len(tickers) > 100:
        raise ValueError("Catálogo inválido ou acima do limite de coleta")
    cache = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"quotes": {}}
    quotes = cache["quotes"]
    errors = []
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    day_utc = datetime.now(timezone.utc).date().isoformat()
    buckets = (quotes,)
    def collected_today(ticker):
        return all(bucket.get(ticker, {}).get("fetched_at", "").startswith(day_utc)
                   for bucket in buckets)
    pending = [ticker for ticker in tickers if not collected_today(ticker)]
    print(f"Ativos já coletados hoje (UTC): {len(tickers) - len(pending)}/{len(tickers)}")
    if not pending:
        print("Coleta diária completa; nenhuma nova requisição necessária.")
    for ticker in pending:
        try:
            item, remaining = collect(ticker, key, today)
            if item["reference"] >= quotes.get(ticker, {}).get("reference", ""):
                quotes[ticker] = item
            else:
                errors.append(f"{ticker}: data anterior ao cache")
            if remaining is not None and remaining <= 10 and ticker != pending[-1]:
                errors.append("Reserva de 10 requisições atingida; coleta parcial.")
                break
        except HTTPError as err:
            errors.append(f"{ticker}: HTTP {err.code}")
            if err.code in (401, 403, 429):
                break
        except Exception as err:
            # Não registra corpo HTTP, cabeçalhos ou chave.
            errors.append(f"{ticker}: {type(err).__name__}")
    cache["quotes"] = {ticker: item for ticker, item in quotes.items() if ticker in tickers}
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
    print(f"Cotações disponíveis: {len(cache['quotes'])}/{len(tickers)}")
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())
