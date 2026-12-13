const $=id=>document.getElementById(id),pages=['Overview','Holdings','Performance','Concentrations','Plan','Simulator','Review','Account'],url=n=>'allokatr-'+pages[n].toLowerCase()+'.html',page=+document.body.dataset.page
const colors=['#00D4E6','#8B7CF6','#FFB020','#00C16A','#E85AA0','#5AC8FA']
const seed={name:'Personal',cash:3500,names:['Global core','US equities','Europe','Bonds','Crypto'],targets:[50,20,12,13,5],limits:[12,45,6,40,65],amount:2500,rows:[
['VWCE',0,42560,36000,70,'ETF','Diversified','Ireland','Global diversification'],
['EIMI',0,16240,14200,30,'ETF','Diversified','Ireland','Emerging markets'],
['MSFT',1,13740,10450,45,'Stock','Technology','US','Cloud infrastructure'],
['AAPL',1,9450,8300,35,'Stock','Technology','US','Consumer ecosystem'],
['V',1,6810,5900,20,'Stock','Finance','US','Payments'],
['SAP',2,7450,5800,50,'Stock','Technology','Germany','Enterprise software'],
['ASML',2,6230,6500,50,'Stock','Technology','Netherlands','Semiconductors'],
['AGGH',3,15360,15400,100,'ETF','Fixed income','Ireland','Bond diversification'],
['BTC',4,4850,3620,75,'Crypto','Digital assets','Unassigned','Alternative assets'],
['ETH',4,2060,2260,25,'Crypto','Digital assets','Unassigned','Alternative assets']]}
const key='allokatr-terminal-3',read=k=>{try{return JSON.parse(localStorage.getItem(k))}catch{return null}},write=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch{}}
let db=read(key)||{active:0,accounts:[structuredClone(seed)]},s=db.accounts[db.active],r=s.rows,n=s.names,filter=Number(new URLSearchParams(location.search).get('p')??-1),period=365,group=0,query='',mode=0
const save=()=>write(key,db),esc=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),sum=a=>a.reduce((x,y)=>x+y,0),money=x=>'€'+Number(x).toLocaleString('en-GB',{maximumFractionDigits:2}),pct=x=>x.toFixed(1)+'%',sign=x=>x>0?'+':x<0?'−':'',delta=(x,t=money)=>'<span class="'+(x>0?'pos':x<0?'neg':'')+'">'+sign(x)+t(Math.abs(x))+'</span>',dot=i=>'<i class="dot" style="--c:'+colors[i%6]+'"></i>',btn=(t,f,c='')=>'<button type="button" class="'+c+'" onclick="'+f+'">'+t+'</button>',link=(t,i,c='',extra='')=>'<a class="btn '+c+'" href="'+url(i)+extra+'">'+t+'</a>',cap=t=>'<span class="cap">'+t+'</span>',bar=(t,a='')=>'<div class="bar end"><h2>'+t+'</h2><div class="tools">'+a+'</div></div>',metrics=a=>'<div class="metrics">'+a.map(([k,v])=>'<div>'+cap(k)+'<b>'+v+'</b></div>').join('')+'</div>',track=(v,t,i=0)=>'<div class="track"><i style="width:'+Math.min(100,v)+'%;--c:'+colors[i%6]+'"></i>'+(t==null?'':'<em style="left:'+t+'%"></em>')+'</div>',table=(h,a)=>'<table><thead><tr>'+h.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+a.map(row=>'<tr>'+row.map((x,i)=>'<td data-label="'+h[i]+'">'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(a.length?'':'<p class="pad">No matching positions.</p>'),options=(a,v)=>a.map((x,i)=>'<option value="'+i+'" '+(i==v?'selected':'')+'>'+esc(x)+'</option>').join(''),select=(a,v,f)=>'<select aria-label="Select view" onchange="'+f+'">'+options(a,v)+'</select>',picker=()=>select(['All portfolios',...n],filter+1,'filter=+this.value-1;draw()'),list=()=>r.filter(x=>filter<0||x[1]===filter),value=a=>sum(a.map(x=>x[2])),cost=a=>sum(a.map(x=>x[3])),weights=()=>n.map((_,i)=>value(r.filter(x=>x[1]===i))),frac=(a,b)=>b?100*a/b:0
if(![1,2,3].includes(page)||!Number.isInteger(filter)||filter>=n.length||filter<0)filter=-1
let total,vals
function identify(){document.querySelectorAll('header,nav,main,section,h1,h2,button,a,select,input,textarea,summary,tr,dialog').forEach((el,i)=>el.dataset.odId=pages[page].toLowerCase()+'-'+el.tagName.toLowerCase()+'-'+i)}
const areas=[
  ['Portfolio',[0,1]],
  ['Analysis',[2,3]],
  ['Plan',[4,5]],
  ['Review',[6]]
]
const area=areas.find(([,ids])=>ids.includes(page))
const viewUrl=i=>url(i)+(filter>=0&&[1,2,3].includes(i)?'?p='+filter:'')
function navigation(){
 return '<nav aria-label="Main">'+areas.map(([name,ids])=>{
   const active=ids.includes(page)
   const destination=active?page:(ids[0]===0 && filter>=0 ? 1 : ids[0])
   return '<a '+(active?'class="on" aria-current="location" ':'')+'href="'+viewUrl(destination)+'">'+name+'</a>'
 }).join('')+'</nav>'
}
function localViews(){
 if(!area||area[1].length===1)return
 const h=document.querySelector('main h1')
 const nav=document.createElement('nav')
 nav.className='views'
 nav.setAttribute('aria-label',area[0]+' views')
 h.replaceWith(nav)
 for(const i of area[1]){
   const label=i===4?'Rebalancing':pages[i]
   if(i===page){
     h.textContent=label
     h.setAttribute('aria-current','page')
     nav.append(h)
   }else{
     const a=document.createElement('a')
     a.href=viewUrl(i)
     a.textContent=label
     nav.append(a)
   }
 }
}
function draw(){
total=value(r);vals=weights()
$('head').innerHTML='<div class="top end"><a class="brand" href="'+url(0)+'"><img src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMjgiIGhlaWdodD0iMTI4IiB2aWV3Qm94PSIwIDAgMTI4IDEyOCI+PHJlY3QgeD0iMCIgeT0iMCIgd2lkdGg9IjEyOCIgaGVpZ2h0PSIxMjgiIGZpbGw9IiMwQjBEMEUiIHN0cm9rZT0ibm9uZSIvPjxnIHRyYW5zZm9ybT0idHJhbnNsYXRlKDEgMSkgc2NhbGUoMS45Njg3NSkiPjxyZWN0IHg9IjAiIHk9IjAiIHdpZHRoPSI2NCIgaGVpZ2h0PSI2NCIgZmlsbD0iIzBCMEQwRSIgc3Ryb2tlPSIjMDBENEU2Ii8+PHBhdGggZmlsbD0iIzAwRDRFNiIgZmlsbC1ydWxlPSJldmVub2RkIiBkPSJNMTAgNTEgMjggMTJIMzdMNTUgNTFINDRMNDAgNDJIMjRMMjAgNTFaTTI4IDMzSDM2TDMyIDI0WiIvPjwvZz48L3N2Zz4K" width="32" height="32" alt="">ALLOKATR</a>'+navigation()+'<div class="tools">'+cap('Demo data &nbsp; / &nbsp; EUR')+btn(hiddenValues?'Show values':'Hide values','privacy()','plain')+link(esc(s.name)+' &nbsp; ⌄',7)+'</div></div>'
$('main').innerHTML=[overview,holdings,performanceView,risk,plan,sim,review,account][page]()
localViews();identify();if($('plot'))chart()
if(hiddenValues)mask()
}
let hiddenValues=read('terminal-mask')||false
function privacy(){hiddenValues=!hiddenValues;write('terminal-mask',hiddenValues);draw()}
function mask(){let w=document.createTreeWalker($('main'),NodeFilter.SHOW_TEXT),a;while(a=w.nextNode())a.data=a.data.replace(/€[0-9.,]+/g,'€••••')}
const title=(t,a='')=>'<div class="heading end"><h1>'+t+'</h1><div class="tools">'+a+'</div></div>'
function historyPanel(v){return '<section><div class="pad"><div class="end">'+cap('Portfolio value · illustrative history')+'<div class="tools">'+[30,90,180,365].map((x,i)=>btn(['1M','3M','6M','1Y'][i],'period='+x+';draw()',period===x?'on plain':'plain')).join('')+'</div></div><div class="flex"><strong>'+money(v)+'</strong><b id="gain"></b></div><div id="plot" data-v="'+v+'" class="chart"></div></div>'+metrics([['Holdings',money(v)],['Cash · separate',money(s.cash)],['Total exposure',money(v+s.cash)]])+'</section>'}
function chart(){
let el=$('plot'),v=+el.dataset.v,seedNo=17,rand=()=>((seedNo=seedNo*16807%2147483647)/2147483647-.5),anchors=[.826,.849,.832,.855,.863,.84,.804,.843,.854,.894,.888,.902,.885,.915,.919,.947,.929,.944,.963,.939,.951,.978,.971,.993,1],series=[]
for(let j=0;j<=365;j++){let t=j/365*24,k=Math.floor(t);series.push(v*(anchors[k]+((anchors[k+1]||1)-anchors[k])*(t-k)+(j===365?0:rand()*.014+Math.sin(j*.77)*.004)))}
let data=series.slice(-period-1),lo=Math.min(...data),hi=Math.max(...data),step=Math.max(1,Math.ceil((hi-lo)/4/100)*100),base=Math.floor(lo/step)*step,levels=Math.ceil((hi-base)/step)||1,w=el.clientWidth-64,h=el.clientHeight-32,Y=x=>h+5-(x-base)/step*h/levels,points=data.map((x,i)=>i*w/period+','+Y(x)).join(' '),svg='<svg><defs><linearGradient id="shade" x2="0" y2="1"><stop stop-color="var(--accent)" stop-opacity=".28"/><stop offset="1" stop-color="var(--accent)" stop-opacity=".015"/></linearGradient></defs>',labels=''
for(let i=0;i<=levels;i++){let x=base+i*step,y=Y(x);svg+='<path stroke="var(--border)" stroke-dasharray="3 4" d="M0 '+y+'H'+w+'"/>';labels+='<span class="axis" style="top:'+y+'px">'+money(x>=1000?x/1000:x)+(x>=1000?'k':'')+'</span>'}
const date=i=>new Date(2026,11,13-period+i).toLocaleDateString('en-GB',{day:'numeric',month:'short'})
for(let i=0;i<=4;i++)labels+='<span class="axis" style="top:'+(h+24)+'px;left:'+i*(w-38)/4+'px;right:auto">'+date(Math.round(period*i/4))+'</span>'
el.innerHTML=svg+'<polygon points="0,'+(h+5)+' '+points+' '+w+','+(h+5)+'" fill="url(#shade)"/><polyline points="'+points+'" stroke="var(--accent)" fill="none" stroke-width="2"/><circle fill="var(--accent)" cx="'+w+'" cy="'+Y(v)+'" r="4"/></svg>'+labels+'<b class="tip" hidden></b>'
$('gain').innerHTML=delta(v-data[0])+' &nbsp; '+delta(frac(v-data[0],data[0]),pct)
let tip=el.lastChild;el.onpointermove=e=>{let x=Math.max(0,Math.min(w,e.clientX-el.getBoundingClientRect().left)),i=Math.round(period*x/w);tip.hidden=false;tip.style.left=Math.min(w-100,x)+'px';tip.textContent=date(i)+' · '+(hiddenValues?'••••':money(Math.round(data[i])))}
el.onpointerleave=()=>tip.hidden=true
}
function overview(){
let angle=0,stops=vals.map((x,i)=>{let a=angle;angle+=frac(x,total);return colors[i%6]+' '+a+'% '+Math.max(a,angle-.5)+'%,var(--surface) '+Math.max(a,angle-.5)+'% '+angle+'%'}).join(',')
return title('Overview',btn('↑ &nbsp;Import CSV','importCSV()')+link('Plan investment &nbsp; →',4,'primary'))+'<div class="grid">'+historyPanel(total)+'<section>'+bar('Allocation',link('Concentrations ↗',3,'plain'))+'<div class="pad end" style="min-height:calc(100% - 60px);gap:24px"><div class="ring" style="background:conic-gradient('+(total?stops:'var(--border),var(--border)')+')"><div class="hole"><strong>'+r.length+'</strong>'+cap('Positions')+'</div></div><div class="legend">'+n.map((x,i)=>'<a class="end" href="'+url(1)+'?p='+i+'"><span>'+dot(i)+esc(x)+'</span><b>'+pct(frac(vals[i],total))+'</b></a>').join('')+'</div></div></section></div><section>'+bar('Portfolios &nbsp; <span class="dim">'+n.length+'</span>',btn('Edit targets','targets()','plain')+btn('+ Portfolio','newPortfolio()'))+table(['Portfolio','Positions','Value','Weight vs target','Current','Target','Gap (pp)','P&L',''],n.map((x,i)=>{let w=frac(vals[i],total),a=r.filter(z=>z[1]===i);return ['<a href="'+url(1)+'?p='+i+'">'+dot(i)+esc(x)+'</a>',a.length,money(vals[i]),track(w,s.targets[i],i),pct(w),pct(s.targets[i]),'<span class="'+(Math.abs(w-s.targets[i])>=2?'warn':'')+'">'+(w-s.targets[i]).toFixed(1)+'</span>',delta(vals[i]-cost(a)),link('→',1,'plain','?p='+i)]}))+'</section>'+link('Monthly review →',6,'plain')
}
window.onresize=()=>{if($('plot')){chart();if(hiddenValues)mask()}}
const field=(label,id,v='',type='number',attrs='')=>'<label>'+cap(label)+'<input required name="'+id+'" type="'+type+'" value="'+esc(v)+'" '+(attrs==='any'?'min="0" step="any"':type==='number'?'min="0" max="999999999" step=".01"':'maxlength="60"')+' '+attrs+'></label>',choice=(label,id,a,v)=>'<label>'+cap(label)+'<select name="'+id+'">'+options(a,v)+'</select></label>'
function modal(t,html,fn,text='Save changes'){
let d=$('modal');d.innerHTML='<form>'+title(t,'<button type="button" class="plain" aria-label="Close" onclick="$(\'modal\').close()">✕</button>')+html+'<p class="neg" id="err" role="alert"></p>'+(fn?'<button class="primary">'+text+'</button>':'')+'</form>'
d.querySelector('form').onsubmit=async e=>{e.preventDefault();if(!fn)return;let o=Object.fromEntries(new FormData(e.target));try{let before=JSON.stringify([r,s.targets,s.limits]);let error=await fn(o);if(error){$('err').textContent=error;return}if(before!==JSON.stringify([r,s.targets,s.limits])){s.overlay=[];s.scenario=null;query=''}
save();d.close();draw()}catch(error){$('err').textContent=error.message}}
d.showModal();identify()
}
function targets(i=-1){
let a=i<0?n:r.filter(x=>x[1]===i),labels=i<0?a:a.map(x=>x[0])
modal(i<0?'Portfolio targets':esc(n[i])+' targets','<p>Weights must add up to 100%. A zero weight excludes a portfolio from planning.</p>'+labels.map((x,j)=>field(esc(x)+' %','w'+j,i<0?s.targets[j]:a[j][4])).join(''),o=>{let v=Object.values(o).map(Number);if(Math.abs(sum(v)-100)>.001)return 'Current total '+pct(sum(v))+'. Adjust to 100%.';if(i<0)s.targets=v;else a.forEach((x,j)=>x[4]=v[j])})
}
function newPortfolio(){modal('New portfolio',field('Name','name','','text')+'<p>Starts at 0%. Edit targets to include it in your plan.</p>',o=>{if(!o.name.trim()||n.includes(o.name.trim()))return 'Choose a unique name.';n.push(o.name.trim());s.targets.push(0)},'Create portfolio')}
const types=['Stock','ETF','Crypto']
function edit(i=-1){
let x=r[i]||['',Math.max(filter,0),0,0,0,'Stock','','','']
modal(i<0?'Add position':'Edit '+esc(x[0]),'<div class="pair">'+field('Symbol','symbol',x[0],'text')+choice('Portfolio','p',n,x[1])+field('Units','units',x[10]??1,'number','any')+field('Unit price · EUR','price',x[2]/(x[10]||1),'number','any')+field('Total cost · EUR','cost',x[3])+field('Target weight %','weight',x[4])+choice('Type','type',types,types.indexOf(x[5]))+field('Sector','sector',x[6],'text')+field('Issuer domicile','country',x[7],'text')+'</div><label>Investment thesis<textarea name="note">'+esc(x[8])+'</textarea></label>'+(i<0?'':'<label class="flex"><input type="checkbox" name="remove">Remove this position</label>'),o=>{if(o.remove){r.splice(i,1);return}if(!o.symbol.trim()||+o.weight>100||+o.units<=0||!Number.isFinite(o.price*o.units))return 'Check symbol, units and target.';r[i<0?r.length:i]=[o.symbol.trim().toUpperCase(),+o.p,Math.round(o.price*o.units*100)/100,+o.cost,+o.weight,types[o.type],o.sector,o.country,o.note,x[9]||'Manual',+o.units]})
}
function cash(){modal('Cash balance',field('Uninvested cash · EUR','cash',s.cash)+'<label class="flex"><input type="checkbox" name="include" '+(s.include?'checked':'')+'>Include cash in exposure weights</label>',o=>{s.cash=+o.cash;s.include=!!o.include})}
function holdings(){
return title('Holdings',btn('+ Portfolio','newPortfolio()')+btn('Import CSV','importCSV()')+btn('+ Position','edit()','primary'))+'<section>'+bar('Positions',picker()+'<input type="search" placeholder="Find symbol" aria-label="Find symbol" oninput="search(this.value)">'+btn('Cash · '+money(s.cash),'cash()'))+'<div id="rows">'+positions()+'</div></section>'+link('Check exposure →',3,'plain',filter<0?'':'?p='+filter)
}
function search(v){query=v;$('rows').innerHTML=positions();identify();if(hiddenValues)mask()}
function positions(){return table(['Symbol','Portfolio','Source','Value','Weight','Target¹','P&L',''],list().filter(x=>x[0].toLowerCase().includes(query.toLowerCase())).map(x=>[esc(x[0]),esc(n[x[1]]),esc(x[9]||'Parqet'),money(x[2]),pct(frac(x[2],vals[x[1]])),pct(x[4]),delta(x[2]-x[3]),btn('Edit','edit('+r.indexOf(x)+')')]))+'<p class="pad dim">¹ Within each portfolio. '+btn('Edit position targets','chooseTargets()','plain')+'</p>'}
function chooseTargets(){if(filter>=0&&vals[filter])return targets(filter);modal('Position targets',n.map((x,i)=>r.some(y=>y[1]===i)?btn(esc(x),'targets('+i+')'):link(esc(x)+' · Add holdings',1,'','?p='+i)).join(''))}
function importCSV(){modal('Import holdings',choice('Broker','b',['Parqet','IBKR Flex'],0)+choice('Destination','p',n,Math.max(filter,0))+choice('Import mode','m',['Add or update','Replace broker holdings'],0)+'<p>Demo accepts CSV position snapshots with Symbol, Quantity and MarketValue in EUR. CostBasis is optional. Replacement removes missing positions from this broker in the selected portfolio. Manual entries stay intact.</p><input required name="file" type="file" accept=".csv"><label class="flex"><input type="checkbox" name="confirm">I confirm replacement if selected</label>',async o=>{
if(+o.m&&!o.confirm)return 'Confirm replacement or use Add or update.'
let lines=(await o.file.text()).trim().split(/\r?\n/),sep=lines[0].includes(';')?';':',',split=l=>l.split(sep).map(v=>v.trim().replace(/^"|"$/g,'')),h=split(lines.shift()).map(v=>v.toLowerCase().replaceAll(' ','')),broker=+o.b?'IBKR':'Parqet',seen=new Set(),a=r.slice()
if(!lines.length)return 'No positions found.'
for(let l of lines){let row=split(l),get=k=>row[h.indexOf(k)],sym=get('symbol'),qty=Number(get('quantity')),v=Number(get('marketvalue')),c=Number(get('costbasis')??v)
if(!sym||!get('marketvalue')||seen.has(sym)||!Number.isFinite(qty+v+c)||qty<=0||v<0||c<0||row.length!==h.length||get('currency')&&get('currency')!=='EUR')return 'Check CSV headers, duplicates and EUR values. No changes made.'
seen.add(sym);let j=a.findIndex(x=>x[0]===sym&&x[1]==o.p&&(x[9]||'Parqet')===broker),x=a[j]||[sym,+o.p,v,c,0,'Stock','Unassigned','Unassigned',''];a[j<0?a.length:j]=[sym,+o.p,v,c,...x.slice(4,9),broker,qty]}
s.rows=r=a.filter(x=>!+o.m||x[1]!=o.p||(x[9]||'Parqet')!==broker||seen.has(x[0]));s.receipt=broker+' · '+seen.size+' positions imported';filter=+o.p;query=''
},'Import into demo')}
function performanceView(){let a=list(),v=value(a),c=cost(a);return title('Performance',picker())+historyPanel(v)+'<section>'+bar('Unrealised returns',link('Edit cost basis →',1,'plain',filter<0?'':'?p='+filter))+metrics([['Cost basis',money(c)],['Gain / loss',delta(v-c)],['Return',c?delta(frac(v-c,c),pct):'—']])+table(['Symbol','Cost basis','Value','P&L','Return'],a.sort((x,y)=>y[2]-y[3]-x[2]+x[3]).map(x=>[esc(x[0]),money(x[3]),money(x[2]),delta(x[2]-x[3]),x[3]?delta(frac(x[2]-x[3],x[3]),pct):'—']))+'</section>'}
const rules=['Stock','ETF','Crypto','Sector','Country']
function limits(){modal('Concentration limits',rules.map((x,i)=>field('Max per '+x+' %','m'+i,s.limits[i])).join('')+field('Monthly budget · EUR','budget',s.budget??3000),o=>{let a=rules.map((_,i)=>+o['m'+i]);if(Math.max(...a)>100)return 'Maximum is 100%.';s.limits=a;s.budget=+o.budget})}
function risk(){
let a=list(),b=new Map(),d=[0,1,6,7,5,8][group],base=value(a)+(s.include&&filter<0?s.cash:0)
for(let x of a){let k=d===1?n[x[1]]:x[d]||'Unassigned';if(!b.has(k))b.set(k,[]);b.get(k).push(x)}
let groups=[...b].sort((a,b)=>value(b[1])-value(a[1]))
return title('Concentrations',picker()+btn('Rules','limits()')+link('Plan →',4,'primary'))+'<section>'+bar('Exposure',select(['Security','Portfolio','Sector','Issuer domicile','Investment type','Thesis'],group,'group=+this.value;draw()'))+'<div class="pad flex" style="gap:3px">'+groups.map(([k,a],i)=>'<div style="background:'+colors[i%6]+';height:38px;flex:'+value(a)+'" title="'+esc(k)+'"></div>').join('')+'</div>'+table(['Group','Contributors','Value','Exposure','Weight','Limit','Status'],groups.map(([k,a],i)=>{let p=frac(value(a),base),m=s.limits[[types.indexOf(a[0][5]),-1,3,4,-1,-1][group]];return [dot(i)+esc(k),esc(a.map(x=>x[0]).join(', ')),money(value(a)),track(p,m,i),pct(p),m==null?'—':pct(m),m==null?'—':p>m?'<span class="warn">Over by '+(p-m).toFixed(1)+' pp</span>':'Within']}))+'<p class="pad dim">Direct holdings only. ETF constituents are excluded. Domicile reflects the issuer’s country.</p></section>'
}
function split(amount,w){
let t=sum(w),raw=w.map(x=>t?amount*x/t:0),a=raw.map(Math.floor)
if(t)raw.map((x,i)=>[i,x-a[i]]).sort((a,b)=>b[1]-a[1]).slice(0,amount-sum(a)).forEach(([i])=>a[i]++)
return a
}
function proposal(sells){
let cents=vals.map(x=>Math.round(x*100)),cash=Math.round(s.amount*100),after=sum(cents)+cash,target=split(after-sum(cents.filter((_,i)=>!s.targets[i])),s.targets),gap=target.map((x,i)=>s.targets[i]?x-cents[i]:0),actions=sells?gap:split(cash,gap.map(x=>Math.max(0,x)))
let trades=r.map(()=>0)
n.forEach((_,i)=>{
let a=r.filter(x=>x[1]===i),alloc=split(cents[i]+actions[i],a.map(x=>x[4])),g=a.map((x,j)=>alloc[j]-Math.round(x[2]*100))
if(!s.targets[i]||!a.length||!sum(a.map(x=>x[4])))return
let changes=sells?g:split(actions[i],g.map(x=>Math.max(0,x)))
a.forEach((x,j)=>trades[r.indexOf(x)]=changes[j])})
let buys=trades.map(x=>Math.max(0,x)),sales=trades.map(x=>Math.max(0,-x)),fund=Math.min(sum(buys),cash+sum(sales))
buys=split(fund,buys);sales=split(Math.max(0,fund-cash),sales)
trades=buys.map((x,i)=>(x-sales[i])/100)
return {trades,after:after/100,buy:sum(buys)/100,sell:sum(sales)/100,rest:(cash-sum(buys)+sum(sales))/100}
}
function plan(){return title('Investment plan',btn('Budget & rules','limits()')+btn('Edit targets','targets()'))+'<section>'+bar('New capital · EUR','<input aria-label="Investment in euros" type="number" step=".01" min="0" max="99999999" value="'+s.amount+'" oninput="amount(this)">'+btn('Existing only','s.amount=0;s.overlay=[];s.scenario=null;save();draw()'))+'<div id="compare">'+comparison()+'</div></section><details><summary>Calculation and limits</summary><p class="pad">Targets use invested value plus new capital. Buy-only proposals split the deposit in proportion to positive gaps. Sales can fund purchases across portfolios. Position targets are normalised within each portfolio. Limits are warnings in this preview and do not cap trades. No fees or taxes are modelled.</p></details>'}
function amount(el){if(!el.checkValidity()||!el.value){$('compare').textContent='Enter a non-negative amount in euros with up to two decimals.';return}s.amount=+el.value;s.overlay=[];s.scenario=null;save();$('compare').innerHTML=comparison();identify();if(hiddenValues)mask()}
function warnings(p){
let m=new Map()
r.forEach((x,i)=>[x[0],x[6],x[7]].forEach((label,j)=>{
let limit=[types.indexOf(x[5]),3,4][j],k=limit+'-'+label
if(!m.has(k))m.set(k,{label,limit,v:0})
m.get(k).v+=x[2]+p.trades[i]
}))
let issues=[...m.values()].filter(x=>frac(x.v,p.after)>s.limits[x.limit]+.00001)
return issues.length?'<div class="pad warn">Above limits · '+issues.map(x=>esc(x.label)+' '+pct(frac(x.v,p.after))+' / '+pct(s.limits[x.limit])).join(' · ')+'</div>':'<p class="pad pos">Within concentration limits</p>'
}
function comparison(){
let a=[proposal(false),proposal(true)]
return '<div class="pad dim">Limits flag breaches without blocking simulated trades. Monthly budget '+money(s.budget??3000)+' · '+(s.amount>(s.budget??3000)?'<span class="warn">Over budget</span>':money((s.budget??3000)-s.amount)+' remaining')+'</div><div class="pair pad">'+a.map((p,j)=>'<section>'+bar(j?'With sales':'Without sales',btn('Simulate →','simulate('+j+')'))+metrics([['Purchases',money(p.buy)],['Sales',money(p.sell)],['Unallocated',money(p.rest)]])+table(['Portfolio','Trade','After','Gap (pp)'],n.map((x,i)=>{let move=sum(p.trades.filter((_,k)=>r[k][1]===i)),w=frac(vals[i]+move,p.after);return [esc(x),delta(move),pct(w),(w-s.targets[i]).toFixed(2)]}))+warnings(p)+'</section>').join('')+'</div>'+bar('Position orders',btn('Position targets','chooseTargets()'))+table(['Security','Current','Without sales','With sales','Target¹'],r.map((x,i)=>[esc(x[0]),money(x[2]),...a.map(p=>delta(p.trades[i])),pct(x[4])]))+'<p class="pad dim">¹ Within portfolio. Positive trades are buys. Negative trades are sales.</p>'
}
function simulate(j){s.overlay=proposal(j===1).trades;s.scenario=j?'With sales':'Without sales';save();location.href=url(5)}
function sim(){
let a=mode?s.sandbox||[]:r,moves=s.overlay||[],v=mode?value(a):sum(a.map((x,i)=>x[2]+(moves[i]||0)))
return title('Simulator',btn('Overlay','mode=0;draw()',mode?'':'on')+btn('Sandbox','mode=1;draw()',mode?'on':'')+btn(mode?'+ Position':'Reset overlay',mode?'hypo()':'s.overlay=[];s.scenario=null;save();draw()'))+'<section>'+bar('<span class="warn">Simulation only</span> · '+(mode?'Independent sandbox':s.scenario||'Holdings overlay'),'')+metrics([['Base',money(mode?0:total)],['Simulated',money(v)],['Net change',delta(v-(mode?0:total))]])+table(['Security','Base','Change','Simulated','Weight',''],a.map((x,i)=>{let y=mode?x[2]:x[2]+(moves[i]||0);return [esc(x[0]),mode?'—':money(x[2]),delta(mode?y:y-x[2]),money(y),pct(frac(y,v)),btn('Adjust','hypo('+i+')')]}))+'</section>'
}
function hypo(i=-1){let a=mode?s.sandbox||[]:r,x=a[i]||['',0,0];modal('Simulated holding',(mode?field('Symbol','symbol',x[0],'text'):'')+field('Simulated value · EUR','v',Math.max(0,x[2]+(mode?0:s.overlay?.[i]||0))),o=>{if(mode){a[i<0?a.length:i]=[o.symbol,0,+o.v];s.sandbox=a}else{(s.overlay??=[])[i]=+o.v-x[2];s.scenario='Custom overlay'}})}
function review(){
let checks=['Import and valuations','Concentrations and contributors','Capital decision and remaining gaps','Cash reconciliation'],links=[1,3,4,1],closed=s.closed
return title('Monthly review',cap('December 2026 · '+(closed?'Completed':'Draft')))+ '<section>'+bar(closed?'Current account · review snapshot in export':'Readiness',btn('Export','download(true)'))+metrics([['Last import',esc(s.receipt||'Demo snapshot')],['Cash',money(s.cash)],['New capital',money(s.amount)],['Off target > 2 pp',vals.filter((x,i)=>Math.abs(frac(x,total)-s.targets[i])>2).length]])+'<form class="pad" id="checks" onchange="draft()" onsubmit="event.preventDefault();draft();s.closed=true;s.snapshot={cash:s.cash,capital:s.amount,receipt:s.receipt,rows:structuredClone(r),targets:[...s.targets],portfolios:[...n],actions:proposal(true).trades};save();draw()">'+checks.map((x,i)=>'<div class="end"><label class="flex"><input type="checkbox" required name="c'+i+'" '+(s.checks?.['c'+i]?'checked':'')+' '+(closed?'disabled':'')+'>'+x+'</label>'+link('Inspect →',links[i],'plain')+'</div>').join('')+'<label>Decision notes<textarea required name="note" '+(closed?'readonly':'')+'>'+esc(s.checks?.note||'')+'</textarea></label>'+(closed?'<p class="pos">Review complete. Holdings unchanged.</p>':'<button class="primary">Complete December review</button>')+'</form></section>'
}
function draft(){if(!s.closed){s.checks=Object.fromEntries(new FormData($('checks')));save()}}
function download(review=false){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(review?{period:'2026-12',checks:s.checks,completed:!!s.closed,...(s.snapshot||{cash:s.cash,capital:s.amount,receipt:s.receipt})}:s,null,2)],{type:'application/json'}));a.download=review?'review.json':'account.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
function account(){return title('Account',btn('New account','rename(true)','primary'))+'<section>'+bar('Demo accounts',btn('Rename','rename(false)'))+table(['Name','Portfolios','Positions',''],db.accounts.map((a,i)=>[esc(a.name),a.names.length,a.rows.length,i===db.active?'Active':btn('Switch','switchTo('+i+')')]))+'</section><section>'+bar('Local data',btn('Export JSON','download()'))+'<p class="pad">Changes stay in this browser. Each new demo account starts with a separate copy of the sample holdings. Historical charts use illustrative values.</p></section>'}
function rename(add){modal(add?'New demo account':'Rename account',field('Account name','name',add?'':s.name,'text'),o=>{if(!o.name.trim()||db.accounts.some(x=>x.name===o.name.trim()))return 'Choose a unique name.';if(add)db.accounts.push({...structuredClone(seed),name:o.name.trim()});else s.name=o.name.trim()})}
function switchTo(i){db.active=i;save();location.href=url(0)}
