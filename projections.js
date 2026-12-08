function calculate(mode,p){
 const n=p.months, start=p.start, aporte=p.aporte;
 let r=0, div=0,tax=0,goal=null,balance=start,total=start,dividends=0;
 const annual=x=>Math.pow(1+x/100,1/12)-1;
 if(mode==='poupanca')r=(1+(p.selic>8.5?.005:annual(p.selic*.7)))*(1+p.tr/100)-1;
 else if(mode==='cdb')r=p.kind==='pre'?annual(p.rate):Math.pow(1+(Math.pow(1+p.rate/100,1/252)-1)*p.pct/100,21)-1;
 else r=annual(p.rate);
 if(mode==='dividendos')div=p.yield/1200;
 if(mode==='independencia-financeira')goal=p.target*1200/p.withdraw;
 let reached=goal!==null&&balance>=goal?0:null;
 const rows=[{month:0,total,balance}], rateTax=d=>d<=180?.225:d<=360?.20:d<=720?.175:.15;
 for(let m=1;m<=n;m++){
 const income=balance*div;dividends+=income;balance=balance*(1+r)+income+aporte;total+=aporte;
 if(!Number.isFinite(balance)||balance>1e25)throw Error('Resultado grande demais. Reduza o prazo ou a taxa.');
 if(goal!==null&&reached===null&&balance>=goal)reached=m;
 rows.push({month:m,total,balance});
 }
 if(mode==='cdb')for(let i=0;i<n;i++){const principal=i===0?start:aporte;const months=n-i;tax+=Math.max(0,principal*(Math.pow(1+r,months)-1))*rateTax(months*30);}
 return {rows,balance,total,tax,net:balance-tax,goal,reached,dividends,nextDividend:balance*div,r};
}
(function(){
const form=document.getElementById('projection-form'),mode=form.dataset.mode,output=document.getElementById('projection-result'),err=document.getElementById('projection-error');
const money=x=>x.toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
function render(){
 if(!form.reportValidity())return;
 const p=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,k==='kind'?v:Number(v)]));
 if(!Object.values(p).every(x=>typeof x==='string'||Number.isFinite(x))||!Number.isInteger(p.months)){err.textContent='Confira os valores e informe meses inteiros.';output.hidden=true;return;}
 try{
 const x=calculate(mode,p),items=[['Patrimônio bruto',x.balance],['Total aportado',x.total],['Ganho ou perda bruta',x.balance-x.total]];
 if(mode==='cdb')items.push(['IR estimado',x.tax],['Patrimônio líquido estimado',x.net]);
 if(mode==='dividendos')items.push(['Dividendos acumulados e reinvestidos',x.dividends],['Dividendo estimado no próximo mês',x.nextDividend]);
 if(x.goal!==null)items.push(['Patrimônio para a meta',x.goal],['Renda mensal teórica ao fim',x.balance*p.withdraw/1200]);
 document.getElementById('projection-cards').innerHTML=items.map(([k,v])=>'<div class="card"><small>'+k+'</small><strong>'+money(v)+'</strong></div>').join('');
 document.getElementById('goal-status').textContent=x.goal===null?'':x.reached===null?'Meta não atingida no prazo informado.':x.reached===0?'Meta já atingida no saldo inicial.':'Primeira projeção de alcance da meta: mês '+x.reached+'.';
 const max=Math.max(1,...x.rows.map(y=>Math.max(y.total,y.balance))),px=i=>55+700*i/p.months,py=v=>205-180*v/max;
 const points=k=>x.rows.map(y=>px(y.month).toFixed(2)+','+py(y[k]).toFixed(2)).join(' ');
 document.getElementById('projection-chart').innerHTML='<title>Saldo bruto e total aportado</title><path d="M55 25V205H755" fill="none" stroke="#9eacbe"/>'+[0,.25,.5,.75,1].map(f=>'<path d="M55 '+py(max*f)+'H755" stroke="#405060" stroke-dasharray="3 5"/>').join('')+'<polyline fill="none" stroke="#e9bc68" stroke-width="3" points="'+points('balance')+'"/><polyline fill="none" stroke="#73d7b6" stroke-width="2" stroke-dasharray="6 4" points="'+points('total')+'"/><text x="55" y="229" fill="#a9b9ca" font-size="12">Mês 0</text><text x="755" y="229" fill="#a9b9ca" text-anchor="end" font-size="12">Mês '+p.months+'</text><text x="55" y="15" fill="#a9b9ca" font-size="12">'+money(max)+'</text>';
 document.getElementById('projection-rows').innerHTML=x.rows.map(y=>'<tr'+(y.month===x.reached?' class="mark"':'')+'><td>'+y.month+'</td><td>'+money(y.total)+'</td><td>'+money(y.balance)+'</td><td>'+money(y.balance-y.total)+'</td></tr>').join('');
 err.textContent='';output.hidden=false;
 }catch(e){err.textContent=e.message;output.hidden=true;}
}
form.addEventListener('submit',e=>{e.preventDefault();render()});form.addEventListener('input',()=>{output.hidden=true;err.textContent='Valores alterados. Clique em Simular para atualizar.';});
document.getElementById('projection-print').addEventListener('click',()=>window.print());
const kind=form.elements.kind;if(kind){const pct=form.elements.pct,sync=()=>{pct.disabled=kind.value==='pre';pct.closest('label').hidden=pct.disabled;};kind.addEventListener('change',sync);sync();}
render();
})();