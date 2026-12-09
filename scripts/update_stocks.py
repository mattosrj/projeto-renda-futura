"""Referências de fechamento e fundamentos atuais para o simulador de ações."""
import json
import math
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "stocks.json"
BASE = "https://api.usebolsai.com/api/v1"

def now():
    return datetime.now(timezone.utc).isoformat()

def number(v, lower, upper):
    return type(v) in (int, float) and math.isfinite(v) and lower <= v <= upper

def reference(raw, today):
    ref = date.fromisoformat(raw)
    if ref > today:
        raise ValueError("referência futura")
    return ref

def quote(payload, code, today):
    if payload.get("ticker") != code:
        raise ValueError("ticker divergente")
    p = payload.get("close")
    ref = reference(payload["trade_date"], today)
    if not number(p, .01, 1000000) or ref.weekday() >= 5:
        raise ValueError("cotação inválida")
    return {"price": round(p, 2), "reference": ref.isoformat(), "fetched_at": now()}

def fundamentals(payload, code, today):
    if payload.get("queried_ticker", payload.get("ticker")) != code:
        raise ValueError("ticker divergente")
    ref = reference(payload["reference_date"], today)
    # Apenas DY explicitamente retornado, em percentual; nunca usar payout como DY.
    dy = payload.get("dividend_yield")
    if dy is None:
        dy = payload.get("dividend_yield_ttm")
    if not number(dy, 0, 100):
        dy = None
    return {"reference": ref.isoformat(), "fetched_at": now(),
            "dy_12m_pct": dy,
            "pl": payload["pl"] if number(payload.get("pl"), -100000, 100000) else None,
            "pvp": payload["pvp"] if number(payload.get("pvp"), -100000, 100000) else None}

def get(path, key):
    request = Request(BASE + path, headers={"X-API-Key": key, "Accept": "application/json",
                                           "User-Agent": "Projeto-Renda-Futura"})
    with urlopen(request, timeout=20) as response:
        raw = response.read(1000001)
        remaining = response.headers.get("X-RateLimit-Remaining")
    if len(raw) > 1000000:
        raise ValueError("resposta excessiva")
    return json.loads(raw), int(remaining) if remaining is not None else None

def catalog_codes():
    catalog = json.loads((ROOT / "stocks-catalog.json").read_text(encoding="utf-8"))
    codes = [x["code"] for x in catalog]
    if not 1 <= len(codes) <= 30 or len(set(codes)) != len(codes):
        raise ValueError("catálogo vazio, duplicado ou acima do limite")
    invalid = [c for c in codes if not valid_ticker(c)]
    if invalid:
        raise ValueError("códigos inválidos: " + ", ".join(invalid))
    return codes

def valid_ticker(code):
    return isinstance(code, str) and re.fullmatch(r"[A-Z][A-Z0-9]{3}(?:[3-6]|11)", code) is not None

def self_test():
    assert all(valid_ticker(c) for c in ("B3SA3", "PETR4", "TAEE11", "AXIA3"))
    assert not any(valid_ticker(c) for c in ("B3SA", "12343", "PETR4F", "PETR99", "../X3"))
    codes = catalog_codes()
    print(f"Catálogo validado: {len(codes)} ativos.")
    today = date(2026, 1, 6)
    assert quote({"ticker":"TEST3","close":10,"trade_date":"2026-01-05"}, "TEST3", today)["price"] == 10
    p = {"ticker":"TEST3","queried_ticker":"TEST3","reference_date":"2025-09-30","dividend_payout":40,"pl":8,"pvp":1.2}
    assert fundamentals(p,"TEST3",today)["dy_12m_pct"] is None
    assert fundamentals({**p,"dividend_yield":6.5},"TEST3",today)["dy_12m_pct"] == 6.5
    assert fundamentals({**p,"dividend_yield":0},"TEST3",today)["dy_12m_pct"] == 0
    assert fundamentals({**p,"dividend_yield":True},"TEST3",today)["dy_12m_pct"] is None
    try:
        quote({"ticker":"WRNG3","close":10,"trade_date":"2026-01-05"}, "TEST3", today)
    except ValueError:
        pass
    else:
        raise AssertionError("ticker divergente aceito")
    print("Testes de validação: OK")

def main():
    key = os.environ.get("BOLSAI_API_KEY", "").strip()
    if not key:
        print("Secret ausente", file=sys.stderr)
        return 1
    codes = catalog_codes()
    cache = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"quotes": {}, "fundamentals": {}}
    errors = []
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    day_utc = datetime.now(timezone.utc).date().isoformat()
    if cache.get("last_success", "").startswith(day_utc) and all(
        c in cache.get("quotes", {}) and c in cache.get("fundamentals", {}) for c in codes
    ):
        print("Coleta completa já realizada hoje (UTC); sem novas requisições.")
        return 0
    stop = False
    # Prioriza as cotações de todos os ativos antes dos indicadores opcionais.
    for group, path, validator in [
        ("quotes", "/stocks/{}/quote", quote),
        ("fundamentals", "/fundamentals/{}", fundamentals),
    ]:
        bucket = cache.setdefault(group, {})
        for code in codes:
            if stop:
                break
            # Reaproveita coletas válidas do dia em novas execuções manuais.
            if bucket.get(code, {}).get("fetched_at", "").startswith(day_utc):
                continue
            try:
                payload, remaining = get(path.format(code), key)
                if remaining is not None and remaining <= 10:
                    stop = True
                    errors.append("Reserva de 10 requisições atingida; coleta interrompida.")
                item = validator(payload, code, today)
                if item["reference"] >= bucket.get(code, {}).get("reference", ""):
                    bucket[code] = item
                else:
                    errors.append(f"{group} {code}: referência anterior")
            except HTTPError as err:
                errors.append(f"{group} {code}: HTTP {err.code}")
                if err.code in (401, 403, 429):
                    stop = True
            except Exception as err:
                errors.append(f"{group} {code}: {type(err).__name__}")
        if stop:
            break
    for group in ("quotes", "fundamentals"):
        cache[group] = {c: x for c, x in cache.get(group, {}).items() if c in codes}
    cache.update(source="Bolsai / B3 e CVM", last_attempt=now(), errors=errors)
    if not errors:
        cache["last_success"] = now()
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    tmp.replace(OUT)
    print(f"Cotações: {len(cache['quotes'])}/{len(codes)}")
    print(f"Fundamentos: {len(cache['fundamentals'])}/{len(codes)}")
    print(f"DY explícito disponível: {sum(x['dy_12m_pct'] is not None for x in cache['fundamentals'].values())}/{len(codes)}")
    for err in errors:
        print(err, file=sys.stderr)
    return int(bool(errors))

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        sys.exit(main())
