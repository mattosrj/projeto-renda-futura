"""Piloto: localizar relatórios de proventos da CVM, sem publicar valores não validados."""
import csv
import io
import json
import re
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from parse_cvm_proventos import parse_petrobras, self_test as parser_self_test

BASE = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/IPE/DADOS/"
DATASET = "https://dados.cvm.gov.br/dataset/cia_aberta-doc-ipe"
ISSUERS = {"PETR4": "33000167000101", "BBAS3": "00000000000191"}
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "pilot-output"
ALLOWED = {"www.rad.cvm.gov.br", "rad.cvm.gov.br"}
REQUIRED = {"CNPJ_Companhia", "Categoria", "Data_Entrega", "Link_Download",
            "Protocolo_Entrega", "Versao", "Tipo", "Assunto"}

def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFD", value or "")
                   if not unicodedata.combining(c)).casefold().strip()

def official_link(url):
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and parts.hostname in ALLOWED and not parts.username and not parts.password and parts.port in (None, 80, 443)

def safe_download(url, limit):
    request = Request(url, headers={"User-Agent": "Projeto-Renda-Futura (piloto CVM)"})
    with urlopen(request, timeout=45) as response:
        final = urlsplit(response.geturl())
        if final.hostname not in ALLOWED | {"dados.cvm.gov.br"} or final.scheme != "https":
            raise ValueError("redirecionamento fora da fonte oficial HTTPS")
        blob = response.read(limit + 1)
    if len(blob) > limit:
        raise ValueError("limite de tamanho excedido")
    return blob

def read_index(blob, year, today, inventory=None, excluded=None):
    results = []
    start = today - timedelta(days=366)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        members = [i for i in z.infolist() if Path(i.filename).name.lower() == f"ipe_cia_aberta_{year}.csv"]
        if len(members) != 1 or members[0].file_size > 150_000_000:
            raise ValueError("estrutura do ZIP inesperada")
        content = z.read(members[0])
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = content.decode("latin-1")
    reader = csv.DictReader(io.StringIO(decoded), delimiter=";")
    if not REQUIRED.issubset(reader.fieldnames or []):
        raise ValueError("cabeçalho IPE incompatível")
    by_cnpj = {v: k for k, v in ISSUERS.items()}
    for row in reader:
        if None in row:
            continue
        ticker = by_cnpj.get(re.sub(r"\D", "", row.get("CNPJ_Companhia") or ""))
        if not ticker:
            continue
        category = normalized(row.get("Categoria"))
        kind = normalized(row.get("Tipo"))
        subject = normalized(row.get("Assunto"))
        explicit = any(x in " ".join((category, kind, subject)) for x in (
            "provento", "dividendo", "juros sobre capital", "remuneracao aos acionistas"))
        notice = "aviso aos acionistas" in category or "aviso aos acionistas" in kind
        if inventory is not None:
            try:
                delivered = date.fromisoformat(row["Data_Entrega"][:10])
                if start <= delivered <= today:
                    counts = inventory.setdefault(ticker, {})
                    label = row.get("Categoria") or "(sem categoria)"
                    counts[label] = counts.get(label, 0) + 1
            except (ValueError, TypeError, KeyError):
                pass
        # Avisos genéricos são apenas candidatos à inspeção; nunca eventos confirmados.
        if not (explicit or notice):
            continue
        reason = None
        try:
            delivery = date.fromisoformat(row["Data_Entrega"][:10])
            version = int(row["Versao"] or 1)
            protocol = (row["Protocolo_Entrega"] or "").strip()
            url = (row["Link_Download"] or "").strip()
            if not start <= delivery <= today:
                reason = "fora_da_janela"
            elif not protocol:
                reason = "protocolo_ausente"
            elif version < 1:
                reason = "versao_invalida"
            elif not official_link(url):
                reason = "link_nao_reconhecido"
        except (TypeError, ValueError, KeyError):
            reason = "metadados_invalidos"
        if reason:
            if excluded is not None and reason != "fora_da_janela":
                excluded.append({"ticker_reference": ticker, "category": row.get("Categoria"),
                                 "delivery": row.get("Data_Entrega"), "reason": reason,
                                 "version_raw": row.get("Versao"), "protocol": row.get("Protocolo_Entrega"),
                                 "link": row.get("Link_Download")})
            continue
        if url.startswith("http://"):
            url = "https://" + url[7:]
        results.append({"ticker_reference": ticker, "issuer_cnpj": ISSUERS[ticker],
                        "delivered_on": delivery.isoformat(), "protocol": protocol,
                        "version": version, "category": row["Categoria"], "url": url,
                        "explicit_proventos": explicit, "document_type": row.get("Tipo", ""),
                        "subject": row.get("Assunto", ""),
                        "index_year": year})
    return results

def dedup(rows):
    # Não confundir reapresentações ou protocolos com pagamentos.
    items = {}
    for r in rows:
        key = (r["issuer_cnpj"], r["protocol"])
        old = items.get(key)
        if old is None or (r["version"], r["delivered_on"]) > (old["version"], old["delivered_on"]):
            items[key] = r
    return sorted(items.values(), key=lambda r: (r["delivered_on"], r["protocol"]), reverse=True)

def diagnose_pdf(row, today):
    blob = safe_download(row["url"], 15_000_000)
    if not blob.startswith(b"%PDF-"):
        return {"status": "not_pdf"}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sample.pdf"
        path.write_bytes(blob)
        result = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True,
                                timeout=30, check=True)
    content = result.stdout.decode("utf-8", errors="replace")
    text = normalized(content)
    # Metadados de diagnóstico, sem republicar o documento nem supor valores.
    fields = {"ticker": bool(re.search(r"\b" + row["ticker_reference"].lower() + r"\b", text)),
              "payment": "pagamento" in text, "record_date": any(x in text for x in ("data-com", "data com", "com direito")),
              "per_share": any(x in text for x in ("por acao", "por acao/unit", "valor unitario")),
              "dividend": "dividendo" in text, "jcp": "juros sobre capital" in text}
    return {"status": "text_extracted" if content.strip() else "no_text",
            "characters": len(content.strip()), "signals": fields,
            "amounts_validated": False,
            "parser": parse_petrobras(content, row, today)}

def self_test():
    fields = sorted(REQUIRED)
    today = date(2026, 12, 9)
    row = {"CNPJ_Companhia": "33.000.167/0001-01", "Categoria": "Relatório Proventos",
           "Data_Entrega": "2026-11-24", "Link_Download": "https://www.rad.cvm.gov.br/ENET/documento",
           "Protocolo_Entrega": "teste-1", "Versao": "1", "Tipo": "", "Assunto": ""}
    target = io.StringIO()
    writer = csv.DictWriter(target, fieldnames=fields, delimiter=";")
    writer.writeheader()
    writer.writerow(row)
    writer.writerow({**row, "Versao": "2"})
    writer.writerow({**row, "Protocolo_Entrega": "teste-2", "Link_Download": "https://example.org"})
    writer.writerow({**row, "Protocolo_Entrega": "teste-3", "Data_Entrega": "2027-01-01"})
    writer.writerow({**row, "Protocolo_Entrega": "teste-4", "Categoria": "Fato Relevante"})
    writer.writerow({**row, "CNPJ_Companhia": "00.000.000/0001-91", "Protocolo_Entrega": "teste-5", "Categoria": "Aviso aos Acionistas"})
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as z:
        z.writestr("ipe_cia_aberta_2026.csv", target.getvalue())
    rows = dedup(read_index(blob.getvalue(), 2026, today))
    assert len(rows) == 2
    assert any(r["version"] == 2 and r["ticker_reference"] == "PETR4" and r["explicit_proventos"] for r in rows)
    assert any(r["ticker_reference"] == "BBAS3" and not r["explicit_proventos"] for r in rows)
    print("Testes de seleção, versão, data e domínio: OK")
    parser_self_test()

def main():
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    rows, errors, inventory, excluded = [], [], {}, []
    for year in (today.year - 1, today.year):
        try:
            rows.extend(read_index(safe_download(f"{BASE}ipe_cia_aberta_{year}.zip", 50_000_000), year, today, inventory, excluded))
        except Exception as exc:
            errors.append(f"IPE {year}: {type(exc).__name__}: {exc}")
    rows = dedup(rows)
    diagnostics = {}
    for ticker in ISSUERS:
        candidates = [r for r in rows if r["ticker_reference"] == ticker]
        candidates.sort(key=lambda r: (r["explicit_proventos"], r["delivered_on"]), reverse=True)
        print(f"{ticker}: categorias no índice: {json.dumps(inventory.get(ticker, {}), ensure_ascii=False)}")
        print(f"{ticker}: {len(candidates)} documentos candidatos (não são pagamentos)")
        if not candidates:
            errors.append(f"{ticker}: nenhum documento encontrado")
            continue
        # Até cinco documentos por empresa para validar o formato com carga mínima.
        for r in candidates[:5]:
            key = r["protocol"]
            try:
                diagnostics[key] = diagnose_pdf(r, today)
            except Exception as exc:
                diagnostics[key] = {"status": "diagnostic_failed", "error": type(exc).__name__}
                errors.append(f"{ticker} {key}: diagnóstico {type(exc).__name__}")
            print(f"{ticker} {r['delivered_on']} {key}: {json.dumps(diagnostics[key], ensure_ascii=False)}")
    OUT.mkdir(exist_ok=True)
    report = {"status": "pilot_unvalidated", "source": DATASET,
              "license": "ODbL 1.0", "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
              "note": "Índice de documentos da CVM; não representa eventos financeiros nem histórico completo de pagamentos.",
              "as_of": today.isoformat(), "documents": rows, "diagnostics": diagnostics, "category_inventory": inventory, "excluded_candidates": excluded, "errors": errors}
    (OUT / "cvm-proventos-piloto.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    from collections import Counter
    print("Motivos de exclusão:", json.dumps(dict(Counter(x["reason"] for x in excluded)), ensure_ascii=False))
    for item in excluded:
        if normalized(item.get("category")) == "relatorio proventos":
            print("Relatório de proventos excluído:", json.dumps(item, ensure_ascii=False))
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        sys.exit(main())
