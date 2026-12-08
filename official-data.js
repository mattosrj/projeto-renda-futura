(() => {
  const form=document.getElementById('projection-form');
  const fund=document.getElementById('funds');
  if(!form && !fund)return;
  const mode=form?.dataset.mode;
  if(form && !['cdb','poupanca'].includes(mode))return;
  const panel=document.createElement('div');
  panel.className='projection-note muted';
  panel.setAttribute('role','status');
  panel.style.cssText='border:1px solid var(--gold);border-radius:8px;padding:12px;margin:12px 0';
  panel.textContent='Consultando a base local de dados oficiais…';
  (form||fund).before(panel);
  const changed=new Set();
  form?.addEventListener('input',e=>changed.add(e.target.name));
  const date=s=>s?.split('-').reverse().join('/')||'indisponível';
  const stamp=s=>new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'})+' (Brasília)';
  const old=(s,days)=>!s||Date.now()-Date.parse(s)>days*86400000;
  const fmt=(v,d=4)=>Number(v).toLocaleString('pt-BR',{maximumFractionDigits:d});
  fetch('https://raw.githubusercontent.com/mattosrj/projeto-renda-futura/main/data/official.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error();return r.json()}).catch(()=>fetch('data/official.json',{cache:'no-cache'}).then(r=>{if(!r.ok)throw Error();return r.json()})).then(data=>{
    panel.textContent='';
    if(form){
      const refs=mode==='cdb'?[['cdi','rate','CDI anual']]:[['selic','selic','Meta Selic anual'],['tr','tr','TR mensal de referência']];
      for(const [key,field,label] of refs){
        const item=data.bcb?.[key], line=document.createElement('p');
        panel.append(line);
        if(!item||!Number.isFinite(item.value)){line.textContent=label+': dado indisponível; premissa manual.';continue;}
        const input=form.elements[field];
        if(!changed.has(field)&&!old(item.fetched_at,3)&&!(mode==='cdb'&&form.elements.kind.value==='pre')){
          input.value=String(item.value);
          input.step='any';
          input.dispatchEvent(new Event('input',{bubbles:true}));
        }
        line.textContent=label+': '+fmt(item.value)+' '+item.unit+' | referência '+date(item.reference)+' | consulta '+stamp(item.fetched_at)+' | Banco Central (SGS).'+(old(item.fetched_at,3)||old(item.reference,7)?' Atenção: dado possivelmente desatualizado.':'');
      }
      const p=document.createElement('p');p.textContent='Valores editáveis e mantidos constantes apenas para projeção. Clique em Simular agora após conferir.';panel.append(p);
    }else{
      const p=document.createElement('p');p.textContent='CVM: dados patrimoniais oficiais. Não são cotações de bolsa nem dividendos pagos; os campos de simulação continuam manuais/demonstrativos.';panel.append(p);
      for(const [code,item] of Object.entries(data.cvm||{})){
        if(!Number.isFinite(item.book_value)||!Number.isFinite(item.net_assets))continue;
        const row=document.createElement('p');row.textContent=code+' — VP/cota: R$ '+fmt(item.book_value,2)+' | patrimônio líquido: R$ '+fmt(item.net_assets,2)+' | referência '+date(item.reference)+' | consulta '+stamp(item.fetched_at)+(old(item.reference,65)?' | Informe possivelmente desatualizado.':'');panel.append(row);
      }
      if(!Object.keys(data.cvm||{}).length){const p=document.createElement('p');p.textContent='Ainda sem informes importados.';panel.append(p);}
    }
    if(data.errors?.length){const p=document.createElement('p');p.textContent='A última coleta teve falhas em uma ou mais fontes; os últimos dados válidos foram preservados.';panel.append(p);}
  }).catch(()=>{panel.textContent='Dados oficiais ainda indisponíveis. Os valores do simulador são premissas manuais, não dados atuais.';});
})();