/* Dicas de campos: visual sob demanda, inclusive em fundos dinâmicos. */
(() => {
  'use strict';
  const descriptions = {
  "Investimento inicial (R$)": "Valor que você já possui ou pretende investir no início da simulação.",
  "Aporte mensal (R$)": "Valor que você pretende acrescentar ao investimento todos os meses. No simulador de FIIs, o aporte e o caixa anterior são usados para comprar cotas inteiras.",
  "Meta mensal (R$)": "Renda mensal em rendimentos que você deseja alcançar com os FIIs. O simulador estima em quantos meses ela pode ser atingida.",
  "Período": "Escolha um prazo fixo de projeção ou calcule até atingir sua meta de renda mensal, dentro do limite de 100 anos.",
  "Categoria para seleção": "Filtra os fundos disponíveis para escolha por categoria, sem alterar o aporte ou os cálculos.",
  "Buscar criptomoeda": "Digite o nome ou o símbolo para filtrar as criptomoedas disponíveis.",
  "Criptomoeda": "Escolha a moeda para consultar seu preço de referência em reais. A escolha não altera a taxa anual hipotética.",
  "Preço de referência (R$)": "Cotação de uma unidade da criptomoeda em reais. Pode ser editada para estimar quantas unidades o valor inicial e o aporte mensal comprariam. Não prevê preços futuros.",
  "Buscar ação": "Digite o código ou nome da empresa para filtrar o seletor de ativos.",
  "Setor econômico": "Filtra as ações pelo setor de atuação. A seleção atual é mantida até escolher outra ação.",
  "Ação": "Escolha uma ação ou unit para consultar a cotação e os fundamentos disponíveis. Em cenário genérico, informe todas as premissas manualmente.",
  "Preço de referência da ação (R$)": "Preço de fechamento informado pela Bolsai/B3, editável para estimar quantas ações inteiras os valores informados comprariam hoje. Não prevê preços futuros.",
  "Buscar fundo": "Digite parte ou todo o código do FII para filtrar o seletor deste cartão. Depois escolha o fundo na lista. A pesquisa respeita a categoria selecionada.",
  "Fundo": "Escolha o FII a simular. A cotação de fechamento é preenchida automaticamente quando disponível. Em Personalizado, informe suas próprias premissas.",
  "Preço de mercado da cota (R$)": "Preço de negociação de uma cota, utilizado para calcular quantas cotas podem ser compradas. A referência de fechamento vem da Bolsai/B3 e pode ser editada. Não confunda com o valor patrimonial da CVM.",
  "Rendimento mensal por cota (R$)": "Valor mensal em reais que cada cota distribuiria neste cenário. Quando disponível, o campo usa uma média mensal estimada pelo DY dos últimos 12 meses da Bolsai. Não é o último pagamento. Você pode alterar o valor; rendimentos futuros não são garantidos.",
  "Cotas iniciais": "Quantidade de cotas do fundo que você já possui no início da projeção. Informe zero se ainda não investiu nele.",
  "Peso do aporte": "Peso relativo deste fundo na divisão do aporte mensal da carteira. Pesos iguais dividem o aporte igualmente; pesos maiores recebem uma parcela maior.",
  "Prazo (meses)": "Número de meses durante os quais o investimento será projetado. Por exemplo, 120 meses correspondem a 10 anos.",
  "Modalidade": "Escolha um CDB prefixado, com taxa anual definida, ou pós-fixado, remunerado por um percentual do CDI.",
  "Taxa prefixada anual ou CDI anual (%)": "Na modalidade prefixada, informe a taxa anual contratada. Na modalidade CDI, use a taxa anual de referência do CDI, preenchida quando há dados oficiais disponíveis.",
  "Percentual do CDI (%)": "Percentual do CDI que o CDB remunera. Por exemplo, 110 significa que o título paga 110% do CDI, e não 110% ao ano.",
  "Selic anual hipotética (%)": "Taxa Selic anual usada como referência para calcular o rendimento da poupança. Pode ser preenchida com dados oficiais e editada para testar outros cenários.",
  "TR mensal hipotética (%)": "Taxa Referencial mensal utilizada no cálculo da poupança. A referência oficial, quando disponível, é mantida constante nesta projeção.",
  "Rentabilidade anual hipotética (%)": "Taxa de retorno anual que você deseja testar. O simulador converte essa taxa em uma taxa mensal equivalente e aplica juros compostos.",
  "Retorno real anual hipotético (%)": "Rentabilidade anual estimada já descontada a inflação. A projeção é apresentada em poder de compra de hoje.",
  "Renda mensal desejada (R$ de hoje)": "Renda mensal que você pretende obter na independência financeira, expressa em reais com o poder de compra atual.",
  "Taxa de retirada anual hipotética (%)": "Percentual do patrimônio que você pretende retirar por ano. Serve para estimar o patrimônio necessário para a meta, sem garantir sua sustentabilidade.",
  "Variação anual do preço (%)": "Valorização ou desvalorização anual hipotética dos ativos. Valores negativos simulam quedas de preço; não inclui os dividendos.",
  "Dividendos anuais sobre o patrimônio (%)": "Percentual anual hipotético do patrimônio distribuído em proventos. Se o DY histórico da ação estiver disponível, ele é usado como premissa editável. Não garante pagamentos futuros. A projeção estima recebimentos mensais e reinveste os valores.",
  "Variação anual hipotética (%)": "Valorização ou desvalorização anual hipotética das criptomoedas. Valores negativos simulam quedas; o retorno real pode ser muito diferente."
};
  const tooltip = document.createElement('div');
  tooltip.className = 'field-tooltip';
  tooltip.hidden = true;
  tooltip.setAttribute('aria-hidden', 'true');
  document.body.append(tooltip);
  let active = null, serial = 0, timer;
  function hide() {
    clearTimeout(timer);
    tooltip.hidden = true;
    active = null;
  }
  function position() {
    if (!active || !active.isConnected || !active.getClientRects().length) { hide(); return; }
    const r = active.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) { hide(); return; }
    const w = tooltip.offsetWidth, h = tooltip.offsetHeight;
    const left = Math.max(8, Math.min(r.left + r.width / 2 - w / 2, innerWidth - w - 8));
    const top = r.top >= h + 14 ? r.top - h - 7 : Math.min(r.bottom + 7, Math.max(8, innerHeight - h - 8));
    tooltip.style.left = left + 'px';
    tooltip.style.top = top + 'px';
  }
  function show(trigger, description) {
    clearTimeout(timer);
    active = trigger;
    tooltip.textContent = description;
    tooltip.hidden = false;
    position();
  }
  function delayHide(trigger) {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (active === trigger && !trigger.matches(':hover, :focus-visible') && !tooltip.matches(':hover')) hide();
    }, 100);
  }
  function decorate(root) {
    root.querySelectorAll('label').forEach(label => {
      if (label.querySelector('.field-help')) return;
      const field = label.querySelector('input, select, textarea');
      const name = Array.from(label.childNodes).filter(n => n.nodeType === Node.TEXT_NODE).map(n => n.textContent).join('').trim();
      const description = descriptions[name];
      if (!field || !description) return;
      const id = 'field-help-description-' + (++serial);
      const desc = document.createElement('span');
      desc.id = id;
      desc.hidden = true;
      desc.textContent = description;
      const trigger = document.createElement('span');
      trigger.className = 'field-help';
      trigger.tabIndex = 0;
      trigger.setAttribute('role','button');
      trigger.setAttribute('aria-label', 'Ajuda: ' + name);
      trigger.setAttribute('aria-describedby', id);
      trigger.textContent = '?';
      if (!field.hasAttribute('aria-label') && !field.hasAttribute('aria-labelledby')) field.setAttribute('aria-label', name);
      field.setAttribute('aria-describedby', [field.getAttribute('aria-describedby'), id].filter(Boolean).join(' '));
      field.before(trigger, desc);
      trigger.addEventListener('pointerenter', e => { if (e.pointerType !== 'touch') show(trigger, description); });
      trigger.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch') delayHide(trigger); });
      trigger.addEventListener('pointerdown', e => { if (e.pointerType === 'mouse') e.preventDefault(); });
      trigger.addEventListener('focus', () => show(trigger, description));
      trigger.addEventListener('blur', () => { if (active === trigger) delayHide(trigger); });
      trigger.addEventListener('click', e => {
        e.preventDefault();
        e.stopPropagation();
        if (e.pointerType === 'touch' || !matchMedia('(hover: hover)').matches || e.detail === 0) show(trigger, description);
      });
      trigger.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); show(trigger, description); }
      });
    });
  }
  tooltip.addEventListener('pointerenter', () => clearTimeout(timer));
  tooltip.addEventListener('pointerleave', () => { if (active) delayHide(active); });
  document.addEventListener('pointerdown', e => { if (active && !active.contains(e.target) && !tooltip.contains(e.target)) hide(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && active) hide(); });
  window.addEventListener('resize', () => { if (active) position(); });
  window.addEventListener('scroll', () => { if (active) position(); }, true);
  decorate(document);
  const funds = document.getElementById('funds');
  if (funds) new MutationObserver(() => {
    if (active && !active.isConnected) hide();
    decorate(funds);
  }).observe(funds, {childList:true, subtree:true});
})();
