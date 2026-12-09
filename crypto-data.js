(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const search = $('crypto-search'), select = $('crypto-asset'), price = $('crypto-price');
  const status = $('crypto-status'), count = $('crypto-count'), units = $('crypto-units');
  const money = new Intl.NumberFormat('pt-BR', {style:'currency', currency:'BRL', maximumFractionDigits:8});
  const quantity = new Intl.NumberFormat('pt-BR', {maximumFractionDigits:12});
  let catalog = [], cache = {}, selected = '', manual = false;
  function numeric(v) { return v !== '' && Number.isFinite(Number(v)) && Number(v) > 0; }
  function updateUnits() {
    const p = Number(price.value), start = Number($('start').value), aporte = Number($('aporte').value);
    if (!numeric(price.value) || !Number.isFinite(start) || start < 0 || !Number.isFinite(aporte) || aporte < 0) {
      units.textContent = 'Informe um preço positivo e valores de investimento válidos.'; return;
    }
    const symbol = catalog.find(c => c.slug === selected)?.symbol || '';
    const a = start / p, b = aporte / p;
    units.textContent = Number.isFinite(a) && Number.isFinite(b) ? 'Equivalência pelo preço informado: investimento inicial ≈ ' + quantity.format(a) + ' ' + symbol + ' · aporte mensal ≈ ' + quantity.format(b) + ' ' + symbol + '. Não representa compras futuras.' : 'Valores fora do limite de cálculo.';
  }
  function reference() {
    const q = cache.quotes?.[selected], time = Date.parse(q?.reference);
    const valid = q && numeric(q.price_brl) && Number.isFinite(time) && time <= Date.now()+300000;
    const age = valid ? Date.now() - time : Infinity;
    if (!manual) price.value = valid && age <= 24*3600000 ? Number(q.price_brl).toLocaleString('en-US',{useGrouping:false,maximumSignificantDigits:15}) : '';
    const date = valid ? new Date(time).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'}) : '';
    status.textContent = (manual ? 'Preço editado manualmente. ' : '') +
      (valid ? 'Referência CoinLore: ' + money.format(q.price_brl) + ' · ' + date + ' (Brasília).' +
      (age > 3*3600000 ? ' Atenção: cotação possivelmente desatualizada.' : '') +
      (age > 24*3600000 ? ' Preenchimento automático suspenso até nova coleta.' : '') :
      'Cotação automática indisponível; é possível informar um preço manualmente.') +
      (cache.errors?.length ? ' Última coleta registrou falhas.' : '');
    updateUnits();
  }
  function filter() {
    const q = search.value.trim().toLocaleLowerCase('pt-BR');
    const hits = catalog.filter(c => (c.name+' '+c.symbol).toLocaleLowerCase('pt-BR').includes(q));
    const items = hits.filter(c => c.slug !== selected);
    const current = catalog.find(c => c.slug === selected);
    if (current) items.unshift(current);
    select.replaceChildren();
    for (const c of items) {
      const option = document.createElement('option');
      option.value = c.slug;
      option.textContent = c.name + ' (' + c.symbol + ')';
      select.append(option);
    }
    if (current) select.value = selected;
    count.textContent = hits.length + (hits.length === 1 ? ' criptomoeda encontrada' : ' criptomoedas encontradas');
  }
  search.addEventListener('input', filter);
  select.addEventListener('change', () => { selected = select.value; manual = false; reference(); });
  price.addEventListener('input', () => { manual = true; reference(); });
  $('crypto-restore').addEventListener('click', () => { manual = false; reference(); });
  $('start').addEventListener('input', updateUnits);
  $('aporte').addEventListener('input', updateUnits);
  async function get(url) {
    const r = await fetch(url, {cache:'no-cache', signal:AbortSignal.timeout(8000)});
    if (!r.ok) throw Error('dados indisponíveis');
    return r.json();
  }
  async function init() {
    try {
      const data = await get('crypto-catalog.json');
      if (!Array.isArray(data)) throw Error('catálogo inválido');
      catalog = data.filter(c=>typeof c.slug==='string'&&typeof c.name==='string'&&typeof c.symbol==='string');
      selected = catalog[0]?.slug || '';
      filter();
    } catch { count.textContent = 'Catálogo indisponível.'; reference(); return; }
    try { cache = await get('https://raw.githubusercontent.com/mattosrj/projeto-renda-futura/main/data/crypto.json'); }
    catch { try { cache = await get('data/crypto.json'); } catch { cache = {}; } }
    if (cache.source !== 'CoinLore' || cache.currency !== 'BRL') cache = {};
    reference();
  }
  init();
})();
