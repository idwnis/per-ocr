// Runs inside Chrome before printing. Sizes every style from the measured line widths,
// justifies each line to its box and puts it on its baseline. Per-line results are left in
// data-sx / data-ws so check.py can find suspicious lines (missing or extra words).
async function run(){
 await Promise.all([...document.fonts].map(f=>f.load()));
 await document.fonts.ready;
 const lines=[...document.querySelectorAll('.ln')];
 const nat=e=>e.querySelector('.t').getBoundingClientRect().width;
 // 1: one font size per style, chosen from the lines' real widths
 for(const c of ['b','s','h','f','l','x','xh']){
  const g=lines.filter(e=>e.classList.contains(c)); if(!g.length)continue;
  const r=g.map(e=>(e.dataset.r-e.dataset.l)/nat(e)).sort((a,b)=>a-b);
  const med=r[Math.floor(r.length/2)];
  const size=parseFloat(getComputedStyle(g[0]).fontSize)*med;
  g.forEach(e=>e.style.fontSize=size+'px');
  document.body.dataset['size_'+c]=size.toFixed(2);
 }
 // 2: justify each line to its measured width, then put it on its baseline
 const log=[];
 for(const e of lines){
  const t=e.querySelector('.t'), W=e.dataset.r-e.dataset.l;
  const n=(t.textContent.match(/ /g)||[]).length, fs=parseFloat(e.style.fontSize);
  let w=nat(e), ws=n?(W-w)/n:0;
  const raw=ws/fs;
  ws=Math.max(WS_LO*fs,Math.min(WS_HI*fs,ws));
  if(!['j','i','f'].includes(e.dataset.k))ws=0;
  t.style.wordSpacing=ws+'px';
  w=nat(e); const sx=W/w;
  log.push(+sx.toFixed(3));
  e.dataset.sx=sx.toFixed(4); e.dataset.ws=raw.toFixed(4);
  const base=e.querySelector('.strut').offsetTop;
  e.style.top=(e.dataset.b-base)+'px';
  const ow=t.offsetWidth;
  e.style.width=ow+'px';
  const rtl=e.dir==='rtl';
  e.style.left=(rtl? e.dataset.r-ow : +e.dataset.l)+'px';
  t.style.transformOrigin=(rtl?'100%':'0')+' 50%';
  t.style.transform='scaleX('+sx+')';
 }
 document.body.dataset.sx=Math.min(...log)+' '+Math.max(...log);
 document.body.dataset.done=1;
}
run();
