(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const search = $('stock-search'), sector = $('stock-sector'), select = $('stock-asset');
  const price = $('stock-price'), status = $('stock-status'), count = $('stock-count');
  const yieldInput = $('yield'), yieldStatus = $('stock-yield-status'), units = $('stock-units');
  const metrics = $('stock-metrics'), restore = $('stock-restore');
  const money = new Intl.NumberFormat('pt-BR', {style:'currency',currency:'BRL'});
  const decimal = new Intl.NumberFormat('pt-BR', {maximumFractionDigits:2});
  const dateFmt = d => new Date(d).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'});
  const referenceFmt = d => d.split('-').reverse().join('/');
  const numeric = (v, min, max) => typeof v === 'number' && Number.isFinite(v) && v >= min && v <= max;
  const validDate = d => typeof d === 'string' && Number.isFinite(Date.parse(d)) && Date.parse(d) <= Date.now()+86400000;
  const age = d => Date.now()-Date.parse(d);
  const clean = t => String(t).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toUpperCase();
  let catalog = [], cache = {}, selected = '', manualPrice = false, manualYield = false;
  function invalidate() { yieldInput.dispatchEvent(new Event('input',{bubbles:true})); }
  function updateUnits() {
    const p = Number(price.value), start = Number($('start').value), aporte = Number($('aporte').value);
    if (!selected || !price.value || !numeric(p,.01,1000000) || !numeric(start,0,1e9) || !numeric(aporte,0,1e9)) {
      units.textContent = ''; return;
    }
    const a = Math.floor(start/p+1e-9), b = Math.floor(aporte/p+1e-9);
    units.textContent = 'Pelo preço informado: investimento inicial ≈ '+decimal.format(a)+' ações (sobra '+money.format(Math.max(0,start-a*p))+'); aporte mensal ≈ '+decimal.format(b)+' ações (sobra '+money.format(Math.max(0,aporte-b*p))+'). Quantidades ilustrativas; a projeção em reais usa capital fracionável, sem arredondamento em ações.';
  }
  function quoteData() {
    const q = cache.quotes?.[selected];
    return q && numeric(q.price,.01,1000000) && validDate(q.reference) && validDate(q.fetched_at) ? q : null;
  }
  function fundamentalsData() {
    const f = cache.fundamentals?.[selected];
    return f && validDate(f.reference) && validDate(f.fetched_at) ? f : null;
  }
  function refreshPrice() {
    if (!selected) { price.value=''; status.textContent='Escolha uma ação para consultar sua cotação de fechamento.'; updateUnits(); return; }
    const q = quoteData(), fresh = q && age(q.reference)<=7*86400000;
    if (!manualPrice) price.value = fresh ? q.price : '';
    status.textContent = (manualPrice?'Preço editado manualmente. ':'') + (q?'Referência de fechamento: '+money.format(q.price)+' · Bolsai / B3 · Pregão: '+referenceFmt(q.reference)+' · Consulta: '+dateFmt(q.fetched_at)+' (Brasília).'+(!fresh||age(q.fetched_at)>3*86400000?' Atenção: dados possivelmente desatualizados.':'')+(!fresh?' Preenchimento automático suspenso.':''):'Cotação automática indisponível. Informe um preço manualmente.')+(cache.errors?.length?' Última coleta com falhas; dados válidos preservados.':'');
    updateUnits();
  }
  function refreshYield() {
    if (!selected) { yieldStatus.textContent='Modo genérico: informe suas próprias premissas. O valor inicial de 5% é apenas ilustrativo.'; metrics.textContent=''; return; }
    const f = fundamentalsData();
    const available = f && numeric(f.dy_12m_pct,0,100);
    const fresh = available && age(f.reference)<=185*86400000 && age(f.fetched_at)<=7*86400000;
    if (!manualYield) yieldInput.value = fresh ? Number(f.dy_12m_pct.toFixed(2)) : '';
    const prefix = manualYield?'Premissa editada manualmente. ':'';
    yieldStatus.textContent = prefix+(available?'DY histórico informado pela Bolsai: '+decimal.format(f.dy_12m_pct)+'% · Referência dos fundamentos: '+referenceFmt(f.reference)+' · Consulta: '+dateFmt(f.fetched_at)+' (Brasília). Não garante proventos futuros.'+(!fresh?' Referência antiga: informe sua premissa manualmente.':''):'DY automático indisponível no plano atual. Informe uma hipótese anual consultada em fonte confiável; não foi atribuído um valor fictício.');
    const items = [];
    if (f && numeric(f.pl,-100000,100000)) items.push('P/L: '+decimal.format(f.pl));
    if (f && numeric(f.pvp,-100000,100000)) items.push('P/VP: '+decimal.format(f.pvp));
    metrics.textContent = items.length?'Fundamentos informativos · '+items.join(' · ')+' · Fonte: Bolsai / CVM · Referência: '+referenceFmt(f.reference)+'.':'';
  }
  function filter() {
    const q = clean(search.value.trim()), s = sector.value;
    const hits = catalog.filter(c=>(s==='all'||c.sector===s)&&clean(c.name+' '+c.code).includes(q));
    const current = catalog.find(c=>c.code===selected);
    const shown = hits.filter(c=>c.code!==selected);
    if(current) shown.unshift(current);
    select.replaceChildren(new Option('Sem ação específica (cenário genérico)',''));
    for (const c of shown) select.add(new Option(c.code+' — '+c.name,c.code));
    select.value=selected;
    count.textContent=hits.length+(hits.length===1?' ativo encontrado':' ativos encontrados')+(current&&!hits.includes(current)?' · seleção atual mantida.':'');
  }
  function changeAsset() {
    selected=select.value; manualPrice=false;manualYield=false;
    price.disabled=!selected;restore.disabled=!selected;
    if(!selected) yieldInput.value='5';
    refreshPrice();refreshYield();invalidate();
  }
  search.addEventListener('input',filter);
  sector.addEventListener('change',filter);
  select.addEventListener('change',changeAsset);
  price.addEventListener('input',()=>{manualPrice=true;refreshPrice();});
  yieldInput.addEventListener('input',e=>{if(e.isTrusted){manualYield=true;refreshYield();}});
  restore.addEventListener('click',()=>{manualPrice=false;manualYield=false;refreshPrice();refreshYield();invalidate();});
  $('start').addEventListener('input',updateUnits);
  $('aporte').addEventListener('input',updateUnits);
  async function get(url) {
    const r=await fetch(url,{cache:'no-cache',signal:AbortSignal.timeout(8000)});
    if(!r.ok)throw Error('dados indisponíveis');
    return r.json();
  }
  async function init(){
    try {
      const data=await get('stocks-catalog.json');
      if(!Array.isArray(data))throw Error();
      catalog=data.filter(c=>typeof c.code==='string'&&typeof c.name==='string'&&typeof c.sector==='string');
      for(const s of [...new Set(catalog.map(c=>c.sector))].sort((a,b)=>a.localeCompare(b,'pt-BR')))sector.add(new Option(s,s));
      filter();
    }catch{count.textContent='Catálogo indisponível; cenário genérico disponível.';return;}
    try{cache=await get('https://raw.githubusercontent.com/mattosrj/projeto-renda-futura/main/data/stocks.json');}
    catch{try{cache=await get('data/stocks.json');}catch{cache={};}}
    if(cache.source!=='Bolsai / B3 e CVM')cache={};
    // Não sobrescreve premissas digitadas durante o carregamento.
    if(selected){refreshPrice();refreshYield();invalidate();}
  }
  init();
})();
