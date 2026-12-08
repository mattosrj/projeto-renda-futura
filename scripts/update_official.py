"""Atualiza cache público de indicadores BCB e dados patrimoniais CVM (sem chaves)."""
import csv, io, json, math, re, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

OUT = Path("data/official.json")
FUNDS = {"GARE11":"37295919000160","MXRF11":"97521225000125","HGLG11":"11728688000147","KNRI11":"12005956000165"}
SERIES = {"selic":(432,"% a.a."),"cdi":(4389,"% a.a."),"tr":(226,"% a.m.")}
BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs."
CVM = "https://dados.cvm.gov.br/dados/FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_"
def now():
    return datetime.now(timezone.utc).isoformat()
def download(url):
    with urlopen(Request(url,headers={"User-Agent":"Projeto-Renda-Futura/1.6"}),timeout=90) as response:
        data=response.read(50_000_001)
    if len(data)>50_000_000: raise ValueError("Arquivo grande demais")
    return data
def number(s):
    n=float(str(s).strip().replace(",","."))
    if not math.isfinite(n) or n<0: raise ValueError("Valor inválido")
    return n
def bcb(code,unit):
    url=f"{BCB}{code}/dados/ultimos/10?formato=json"
    rows=json.loads(download(url))
    ref=datetime.now(timezone.utc).date()
    valid=[(datetime.strptime(r["data"],"%d/%m/%Y").date(),number(r["valor"])) for r in rows if r.get("valor") not in ("",None)]
    day,val=max(x for x in valid if x[0]<=ref)
    return {"value":val,"reference":day.isoformat(),"unit":unit,"source":"Banco Central do Brasil (SGS)","url":url,"fetched_at":now()}
def cvm(year):
    url=f"{CVM}{year}.zip"
    result={}
    by_cnpj={v:k for k,v in FUNDS.items()}
    with zipfile.ZipFile(io.BytesIO(download(url))) as z:
        name=next(n for n in z.namelist() if "complemento" in n.lower() and n.lower().endswith(".csv"))
        blob=z.read(name)
        try: content=blob.decode("utf-8-sig")
        except UnicodeDecodeError: content=blob.decode("latin-1")
        reader=csv.DictReader(io.StringIO(content),delimiter=";")
        if not {"Data_Referencia","Versao","Valor_Patrimonial_Cotas"}.issubset(reader.fieldnames or []): raise ValueError("Layout CVM inesperado")
        for row in reader:
            code=by_cnpj.get(re.sub(r"\D","",row.get("CNPJ_Fundo_Classe") or row.get("CNPJ_Fundo") or ""))
            if not code: continue
            try:
                date=datetime.strptime(row["Data_Referencia"],"%Y-%m-%d").date().isoformat()
                version=int(row["Versao"])
                vp=number(row["Valor_Patrimonial_Cotas"])
                pl=number(row["Patrimonio_Liquido"])
                if date>datetime.now(timezone.utc).date().isoformat() or vp<=0: continue
            except (ValueError,TypeError,KeyError): continue
            old=result.get(code,{})
            if (date,version) <= (old.get("reference",""),old.get("version",0)): continue
            result[code]={"book_value":vp,"net_assets":pl,"reference":date,"version":version,"source":"CVM - Informe Mensal Estruturado","url":url,"fetched_at":now()}
    if not result: raise ValueError("Nenhum FII identificado no informe")
    return result
def main():
    data=json.loads(OUT.read_text()) if OUT.exists() else {"bcb":{},"cvm":{}}
    errors=[]
    for key,(code,unit) in SERIES.items():
        try:
            val=bcb(code,unit)
            if val["reference"]>=data["bcb"].get(key,{}).get("reference",""): data["bcb"][key]=val
        except Exception as e: errors.append(f"BCB {key}: {e}")
    try:
        year=datetime.now(timezone.utc).year
        reports=cvm(year)
        for key,val in reports.items():
            old=data["cvm"].get(key,{})
            if (val["reference"],val["version"]) >= (old.get("reference",""),old.get("version",0)): data["cvm"][key]=val
        missing=set(FUNDS)-set(reports)
        if missing: errors.append("CVM sem registros neste ano: "+", ".join(sorted(missing)))
    except Exception as e: errors.append(f"CVM: {e}")
    data["last_attempt"]=now()
    data["errors"]=errors
    OUT.parent.mkdir(exist_ok=True)
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    tmp.replace(OUT)
    for error in errors: print(error,file=sys.stderr)
    return 1 if errors else 0
if __name__=="__main__":
    sys.exit(main())
