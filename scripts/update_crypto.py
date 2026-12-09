"""Atualiza referências em BRL para o simulador educacional."""
import json, math, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "crypto.json"
CATALOG = ROOT / "crypto-catalog.json"

def now():
    return datetime.now(timezone.utc)

def timestamp(raw):
    d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if d.tzinfo is None or d > now() + timedelta(minutes=5):
        raise ValueError("data inválida")
    return d.astimezone(timezone.utc)

def parse(payload, catalog):
    synced = timestamp(payload["meta"]["synced_at"])
    if now() - synced > timedelta(hours=6):
        raise ValueError("fonte atrasada")
    rows = payload["data"]
    values, errors = {}, []
    for coin in catalog:
        slug, symbol = coin["slug"], coin["symbol"]
        try:
            row = rows[slug]
            if row["symbol"].upper() != symbol or row["nameid"] != slug:
                raise ValueError("ativo divergente")
            price = float(row["prices"]["BRL"])
            if not math.isfinite(price) or price <= 0:
                raise ValueError("cotação inválida")
            values[slug] = {"price_brl": price, "reference": synced.isoformat(),
                            "fetched_at": now().isoformat()}
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            errors.append(symbol)
    return values, errors

def self_test():
    coins = [{"slug": "bitcoin", "symbol": "BTC"}]
    p = {"meta": {"synced_at": now().isoformat()}, "data": {
        "bitcoin": {"symbol": "BTC", "nameid": "bitcoin", "prices": {"BRL": "123.456"}}}}
    assert parse(p, coins)[0]["bitcoin"]["price_brl"] == 123.456
    p["data"]["bitcoin"]["symbol"] = "ETH"
    assert parse(p, coins)[1] == ["BTC"]
    print("Testes de validação: OK")

def main():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    if not 1 <= len(catalog) <= 100:
        raise ValueError("catálogo inválido")
    cache = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"quotes": {}}
    errors = []
    try:
        query = urlencode({"ids": ",".join(c["slug"] for c in catalog), "vs": "brl"})
        req = Request("https://api.coinlore.com/api/v2/price/?" + query,
                      headers={"Accept": "application/json", "User-Agent": "Projeto-Renda-Futura"})
        with urlopen(req, timeout=30) as response:
            raw = response.read(1000001)
        if len(raw) > 1000000:
            raise ValueError("resposta excessiva")
        values, errors = parse(json.loads(raw), catalog)
        for slug, item in values.items():
            if item["reference"] >= cache["quotes"].get(slug, {}).get("reference", ""):
                cache["quotes"][slug] = item
            else:
                errors.append(slug + ": referência anterior")
    except Exception as exc:
        errors = [type(exc).__name__]
    # Apenas referências de preço utilizadas no portal; sem copiar resposta integral.
    cache["quotes"] = {c["slug"]: cache["quotes"][c["slug"]] for c in catalog if c["slug"] in cache["quotes"]}
    cache.update(source="CoinLore", currency="BRL", last_attempt=now().isoformat(), errors=errors)
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    tmp.replace(OUT)
    print(f"Cotações disponíveis: {len(cache['quotes'])}/{len(catalog)}")
    if errors:
        print("Falhas:", ", ".join(errors), file=sys.stderr)
    return int(bool(errors))

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        sys.exit(main())
