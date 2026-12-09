"""Extração conservadora de candidatos; não confirma pagamentos nem calcula DY."""
import re
import unicodedata
from datetime import date
from decimal import Decimal

MONTHS = {m:i for i,m in enumerate(
    "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split(),1)}
DATE = r"(\d{1,2}) de (" + "|".join(MONTHS) + r") de (\d{4})"
MONEY = r"(\d{1,3}(?:\.\d{3})*,\d{1,12})"
CLASS = r"por acao ordinaria e preferencial(?: em circulacao)?"

def flat(text):
    return re.sub(r"\s+", " ", "".join(c for c in unicodedata.normalize("NFD",text)
                   if not unicodedata.combining(c)).casefold()).strip()

def parse_date(match):
    day, month, year = match
    return date(int(year), MONTHS[month], int(day))

def amount(text):
    return Decimal(text.replace(".", "").replace(",", "."))

def parse_petrobras(text, row, today):
    """Reconhece somente o modelo de duas parcelas com valor bruto declarado por ON e PN."""
    if row["ticker_reference"] != "PETR4":
        return {"status":"unsupported_format", "candidates":[]}
    t = flat(text)
    base = re.search(r"data base:\s*.{0,220}?negociadas na b3,?\s*a data base sera em "+DATE,t)
    total = re.search(r"valor a ser pago:\s*r\$\s*"+MONEY+r"\s*"+CLASS,t)
    parcels = list(re.finditer(r"\b(primeira|segunda) parcela,?\s*(?:no valor de|de)\s*r\$\s*"+MONEY+r"\s*"+CLASS+r",?\s*sera paga em "+DATE,t))
    if not ("petrobras" in t and base and total and len(parcels)==2
            and {p.group(1) for p in parcels}=={"primeira","segunda"}):
        return {"status":"unsupported_format","candidates":[]}
    try:
        record = parse_date(base.groups())
        declared = date.fromisoformat(row["delivered_on"])
        total_value = amount(total.group(1))
        if not declared <= record or not Decimal("0") < total_value <= Decimal("1000"):
            raise ValueError("data ou total inválido")
        events=[]
        for p in parcels:
            pay = parse_date(p.groups()[2:5])
            value = amount(p.group(2))
            if not record <= pay or not Decimal("0") < value <= total_value:
                raise ValueError("parcela inválida")
            events.append({"ticker":"PETR4","share_class":"PN","also_applies_to":["PETR3"],
                "gross_declared_brl":str(value),"record_date":record.isoformat(),
                "scheduled_payment_date":pay.isoformat(),"installment":p.group(1),
                "type":"indefinido","payment_status":"agendado" if pay>today else "data_passada_sem_confirmacao",
                "source_url":row["url"],"protocol":row["protocol"],"version":row["version"],
                "requires_review":True,"eligible_for_dy":False})
        if sum(Decimal(e["gross_declared_brl"]) for e in events)!=total_value:
            raise ValueError("soma das parcelas não confere")
        if events[0]["scheduled_payment_date"]==events[1]["scheduled_payment_date"]:
            raise ValueError("datas de parcelas iguais")
        return {"status":"candidate_extracted","declared_total_brl":str(total_value),"candidates":events}
    except (ValueError, ArithmeticError):
        return {"status":"validation_failed","candidates":[]}

def self_test():
    # Fixture sintética do formato observado, sem reproduzir documento oficial.
    row={"ticker_reference":"PETR4","delivered_on":"2026-11-10","url":"https://www.rad.cvm.gov.br/test",
         "protocol":"teste","version":1}
    sample=("Petrobras. Data base: Para ações negociadas na B3, a data base será em 21 de dezembro de 2026. "
            "Valor a ser pago: R$ 1,20 por ação ordinária e preferencial. "
            "A primeira parcela, no valor de R$ 0,60 por ação ordinária e preferencial, será paga em 22 de fevereiro de 2027. "
            "A segunda parcela, no valor de R$ 0,60 por ação ordinária e preferencial, será paga em 22 de março de 2027.")
    result=parse_petrobras(sample,row,date(2026,12,9))
    assert result["status"]=="candidate_extracted"
    assert len(result["candidates"])==2
    assert all(e["type"]=="indefinido" and not e["eligible_for_dy"] and e["payment_status"]=="agendado" for e in result["candidates"])
    assert parse_petrobras(sample.replace("R$ 1,20","R$ 1,30"),row,date(2026,12,9))["status"]=="validation_failed"
    assert parse_petrobras(sample,{**row,"ticker_reference":"BBAS3"},date(2026,12,9))["status"]=="unsupported_format"
    assert parse_petrobras(sample.replace("22 de março","30 de fevereiro"),row,date(2026,12,9))["status"]=="validation_failed"
    print("Testes do interpretador: OK")

if __name__=="__main__":
    self_test()
