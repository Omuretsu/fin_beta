const yen = new Intl.NumberFormat('ja-JP', { style: 'currency', currency: 'JPY', maximumFractionDigits: 0 });
const number = new Intl.NumberFormat('ja-JP', { maximumFractionDigits: 2 });
const pct = (value, digits = 1) => value == null ? '—' : `${(value * 100).toFixed(digits)}%`;
const decimal = value => value == null ? '—' : Number(value).toFixed(3);
let holdings = [];
let newTrades = [];
let lastResult = null;

function text(element, value) { element.textContent = value; }
function holdingRows() {
  const tbody = document.querySelector('#holdingsTable tbody'); tbody.replaceChildren();
  const template = document.querySelector('#holdingRow');
  holdings.forEach(holding => {
    const row = template.content.cloneNode(true);
    text(row.querySelector('.ticker'), holding.ticker); text(row.querySelector('.name'), holding.name);
    text(row.querySelector('.quantity'), number.format(holding.quantity)); text(row.querySelector('.price'), yen.format(holding.current_price)); text(row.querySelector('.value'), yen.format(holding.market_value));
    const trade = row.querySelector('.trade'); trade.dataset.ticker = holding.ticker;
    tbody.append(row);
  });
}
function renderNewTrades() {
  const container = document.querySelector('#newTrades'); container.replaceChildren();
  newTrades.forEach((trade, index) => {
    const chip = document.createElement('span'); chip.className = 'chip';
    chip.append(`${trade.ticker} ${trade.name || ''}: +${number.format(trade.quantity)}株 `);
    const remove = document.createElement('button'); remove.textContent = '×'; remove.ariaLabel = `${trade.ticker} を削除`; remove.onclick = () => { newTrades.splice(index, 1); renderNewTrades(); };
    chip.append(remove); container.append(chip);
  });
}
function currentTrades() {
  const existing = [...document.querySelectorAll('.trade')].map(input => ({ ticker: input.dataset.ticker, quantity: Number(input.value || 0) })).filter(t => t.quantity !== 0);
  return [...existing, ...newTrades];
}
function card(label, value) { const el = document.createElement('div'); el.className='card'; el.innerHTML = `<span>${label}</span><strong>${value}</strong>`; return el; }
function renderResult(result) {
  lastResult = result; document.querySelector('#results').hidden = false;
  const p = result.portfolio, cards = document.querySelector('#portfolioCards'); cards.replaceChildren(
    card('ポートフォリオ β（対象分）', decimal(p.beta)), card('年率ボラティリティ（対象分）', pct(p.volatility_annualized)),
    card('想定評価損益（対象分）', yen.format(p.scenario_pnl)), card('データ・カバー率', pct(p.coverage_ratio))
  );
  text(document.querySelector('#resultMeta'), `${result.benchmark} / 直近${result.window}営業日 / 基準日 ${p.as_of_date || '—'}。対象評価額 ${yen.format(p.covered_market_value)} / 総評価額 ${yen.format(p.total_market_value)}。${result.benchmark_note ? ` ${result.benchmark_note}。` : ''}`);
  const tbody = document.querySelector('#resultTable tbody'); tbody.replaceChildren();
  result.positions.forEach(row => { const tr=document.createElement('tr'); [row.ticker,row.name,yen.format(row.market_value),pct(row.weight),decimal(row.beta),decimal(row.beta_contribution),decimal(row.correlation),decimal(row.r_squared),pct(row.volatility_annualized),number.format(row.sample_count),yen.format(row.scenario_pnl)].forEach((value,index)=>{const td=document.createElement('td');td.textContent=value;if(index>1)td.className='number';tr.append(td);}); tbody.append(tr); });
  const warningBox=document.querySelector('#warnings'); const list=warningBox.querySelector('ul'); list.replaceChildren(); result.warnings.forEach(w=>{const li=document.createElement('li');li.textContent=`${w.ticker}: ${w.message}`;list.append(li);}); warningBox.hidden=!result.warnings.length;
}
async function loadHoldings() {
  const response = await fetch('/api/holdings'); const data = await response.json(); if (!response.ok) throw new Error(data.error);
  holdings=data.holdings; text(document.querySelector('#sourceFile'), data.source_file); text(document.querySelector('#holdingCount'), `${holdings.length}銘柄`); holdingRows();
}
async function analyze() {
  const error=document.querySelector('#error'); text(error, ''); const button=document.querySelector('#analyze'); button.disabled=true; button.textContent='価格データを取得・計算中…';
  try { const response=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({benchmark:document.querySelector('#benchmark').value,window:Number(document.querySelector('#window').value),scenario_return:Number(document.querySelector('#scenario').value)/100,trades:currentTrades()})}); const data=await response.json(); if(!response.ok)throw new Error(data.error); renderResult(data); }
  catch(err) { text(error, err.message); } finally { button.disabled=false; button.textContent='感応度を計算'; }
}
function exportCsv() {
  if (!lastResult) return; const headers=['ticker','name','symbol','quantity','trade_quantity','current_price','market_value','weight','beta','beta_contribution','correlation','r_squared','alpha_daily','volatility_annualized','sample_count','as_of_date','scenario_pnl'];
  const quote=value => `"${String(value ?? '').replaceAll('"','""')}"`; const csv=[headers.join(','),...lastResult.positions.map(row=>headers.map(key=>quote(row[key])).join(','))].join('\r\n');
  const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'})); const link=document.createElement('a');link.href=url;link.download=`beta_metrics_${lastResult.benchmark}_${lastResult.window}d.csv`;link.click();URL.revokeObjectURL(url);
}
document.querySelector('#addTrade').onclick=()=>{const ticker=document.querySelector('#newTicker').value.trim().toUpperCase(),quantity=Number(document.querySelector('#newQuantity').value);if(!ticker||!Number.isFinite(quantity)||quantity<=0){text(document.querySelector('#error'),'未保有銘柄はコードと正の買付株数を入力してください。');return;}newTrades.push({ticker,name:document.querySelector('#newName').value.trim(),symbol:document.querySelector('#newSymbol').value.trim()||`${ticker}.T`,quantity});['newTicker','newName','newSymbol','newQuantity'].forEach(id=>document.querySelector(`#${id}`).value='');text(document.querySelector('#error'),'');renderNewTrades();};
document.querySelector('#analyze').onclick=analyze; document.querySelector('#exportCsv').onclick=exportCsv;
loadHoldings().catch(error=>text(document.querySelector('#error'),error.message));
