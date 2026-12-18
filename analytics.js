(() => {
  const info = JSON.parse($('#payload').dataset.info);
  const meetings=new Map();
  for (const [day,id,,code] of info.entries) {
    if (!meetings.has(id)) meetings.set(id,{day,id,code,total:0});
    meetings.get(id).total++;
  }
  for (const row of [...meetings.values()].sort((x,y)=>y.day.localeCompare(x.day)||y.id-x.id).slice(0,4)) {
    const line=node('div','',$('#latest'));
    line.className='row';
    node('b',row.day+' · '+row.code+' #'+row.id,line);
    node('small',row.total+' marks',line);
  }
  if (!meetings.size) node('p','No confirmed sessions in this period.',$('#latest'));
  const criteria = $('#criteria');
  const currentTab = () => location.hash || '#overview';
  function filters() {
    $('#reset').href = '/' + currentTab();
    criteria.action = '/' + currentTab();
  }
  filters();
  addEventListener('hashchange', filters);
  $('#report-type').onchange = () => {
    if ($('#report-type').value!=='individual') $('input[name=student]',criteria)?.remove();
    criteria.requestSubmit();
  };
  $('#individual-picker')?.addEventListener('change',e=>location.href=e.target.value);
  criteria.onsubmit = () => $('button',criteria).setAttribute('aria-busy','true');
  $('select[name=scope]',criteria).onchange=()=> $('input[name=student]',criteria)?.remove();
  $('.print-profile')?.addEventListener('click', () => {
    location.hash = 'report';
    setTimeout(() => window.print(),200);
  });
  for (const card of all('[data-jump]')) card.onclick = () => {
    const id = card.dataset.jump;
    const target = id==='calendar' ? $('.calendar') : $('[data-chart="'+id+'"]');
    if (target) setTimeout(() => target.scrollIntoView({block:'center'}),100);
  };
  function node(tag, text, parent) {
    const el = document.createElement(tag);
    el.textContent = text;
    parent.append(el);
    return el;
  }
  for (const table of all('table.paged')) {
    const body = table.tBodies[0];
    const rows = [...body.rows];
    const pager = document.createElement('div');
    pager.className='actions pager';
    table.parentElement.after(pager);
    if (!rows.length) {pager.textContent='No matching records.'; continue;}
    let page=0;
    const prev=node('button','Previous',pager), label=node('small','',pager), next=node('button','Next',pager);
    function refresh() {
      rows.forEach((r,i) => r.classList.toggle('offpage',Math.floor(i/15)!==page));
      prev.disabled=page===0;
      next.disabled=(page+1)*15>=rows.length;
      label.textContent='Page '+(page+1)+' of '+Math.ceil(rows.length/15)+' · '+rows.length+' rows';
      body.replaceChildren(...rows);
    }
    prev.onclick=()=>{page--;refresh();};
    next.onclick=()=>{page++;refresh();};
    [...table.tHead.rows[0].cells].forEach((cell,i)=>{
      const button=node('button',cell.textContent,cell);
      cell.firstChild.remove();
      let dir=1;
      const val=r=>r.cells[i].textContent.trim();
      button.onclick=()=>{
        rows.sort((a,b)=>{
          const x=val(a), y=val(b);
          const result=/^\d+(\.\d+)?%?$/.test(x)&&/^\d+(\.\d+)?%?$/.test(y) ?
            parseFloat(x)-parseFloat(y) : x.localeCompare(y,'en',{numeric:true});
          return dir*result;
        });
        dir*=-1; page=0; refresh();
      };
    });
    refresh();
  }
  const palette=['#198160','#ce8c18','#ba3451'];
  const iso=d=>d.toISOString().slice(0,10);
  const pct=(p,n)=>(100*p/n).toFixed(2)+'%';
  function trend() {
    const map = new Map();
    const mode=$('#interval').value;
    for(const [day,,mark] of info.entries) {
      const d=new Date(day+'T00:00:00Z');
      if(mode==='Weekly') d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);
      const key=mode==='Monthly'?day.slice(0,7):iso(d);
      const bucket=map.get(key)||[0,0];
      bucket[0]+=Number(mark==='Present'); bucket[1]++;
      map.set(key,bucket);
    }
    return [...map].sort().map(([key,[p,n]])=>[key,pct(p,n)]);
  }
  function draw() {
    const ink=getComputedStyle(document.body).color;
    for (const el of all('canvas[data-chart]')) {
      Chart.getChart(el)?.destroy();
      const id=el.dataset.chart, donut=id==='distribution', horizontal=id==='absence';
      const total=info.counts.reduce((x,y)=>x+y,0);
      const data=donut?['Present','Late','Absent'].map((k,i)=>[k,info.counts[i]]):
        id==='trend'?trend():info[id==='classes'?'classes':'absent'];
      const key=$('.key',el.closest('.plot'));
      key.replaceChildren();
      const empty=!total||!data.length;
      el.parentElement.hidden=empty;
      if(empty){key.textContent=horizontal?'No recorded absences.':'No attendance recorded.';continue;}
      const desc=data.map(([name,v])=>name+' · '+v+(donut?' ('+pct(v,total)+')':''));
      for(const line of desc) node('span',line,key);
      const axes={ticks:{color:ink},grid:{color:ink+'18'}};
      const values={...axes,beginAtZero:true,...(horizontal?{}:{max:100})};
      new Chart(el,{type:donut?'doughnut':id==='trend'?'line':'bar',
        data:{labels:data.map(r=>r[0]),datasets:[{
          data:data.map(r=>r[1]==='N/A'?null:parseFloat(r[1])),
          backgroundColor:donut?palette:horizontal?palette[2]:'#c49530',
          borderColor:donut?getComputedStyle(el.closest('.plot')).backgroundColor:'#bf8623',
          borderWidth:2, borderRadius:5,pointRadius:4
        }]},options:{responsive:true,maintainAspectRatio:false,animation:false,
          indexAxis:horizontal?'y':'x',
          plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>desc[c.dataIndex]}}},
          scales:donut?{}:{x:horizontal?values:axes,y:horizontal?axes:values}}});
    }
  }
  $('#interval').onchange=draw;
  $('#theme').addEventListener('click',draw);
  draw();
  for (const cal of all('.calendar')) {
    const dates=Object.create(null);
    for(const [day,sid,mark,code] of info.entries){
      const batch=(dates[day]??={});
      const rec=(batch[sid]??={code,Present:0,Late:0,Absent:0});
      rec[mark]++;
    }
    let month=new Date((Object.keys(dates).sort().pop()||info.today).slice(0,7)+'-01T00:00:00Z');
    const days=$('.days',cal), detail=$('.day-detail',cal);
    function render() {
      days.replaceChildren(); detail.replaceChildren();
      $('.month',cal).textContent=month.toLocaleDateString('en-US',{month:'long',year:'numeric',timeZone:'UTC'});
      for(const name of ['Sun','Mon','Tue','Wed','Thu','Fri','Sat']) node('small',name,days);
      for(let i=0;i<month.getUTCDay();i++) node('span','',days);
      let count=0;
      for(const d=new Date(month); d.getUTCMonth()===month.getUTCMonth(); d.setUTCDate(d.getUTCDate()+1)){
        const day=iso(d), list=Object.entries(dates[day]||{});
        const b=node('button',d.getUTCDate(),days);
        b.disabled=!list.length;
        if(!list.length)continue;
        count++;
        const present=list.reduce((x,[,r])=>x+r.Present,0);
        const n=list.reduce((x,[,r])=>x+r.Present+r.Late+r.Absent,0);
        b.className=present/n>=.9?'r0':present/n>=.8?'r1':'r2';
        b.title=day+' · '+list.length+' sessions · '+pct(present,n)+' present';
        b.setAttribute('aria-label',b.title);
        b.onclick=()=>{
          detail.replaceChildren();
          for(const [id,r] of list) node('p',day+' · '+r.code+' #'+id+' · Present '+r.Present+' · Late '+r.Late+' · Absent '+r.Absent,detail);
        };
      }
      if(!count)detail.textContent='No sessions this month.';
    }
    $('.prev',cal).onclick=()=>{month.setUTCMonth(month.getUTCMonth()-1);render();};
    $('.next',cal).onclick=()=>{month.setUTCMonth(month.getUTCMonth()+1);render();};
    render();
  }
})();
