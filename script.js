'use strict';
const $ = (selector, root = document) => root.querySelector(selector);
const all = (selector, root = document) => [...root.querySelectorAll(selector)];
const csrf = $('meta[name="csrf-token"]').content;
const cid = document.body.dataset.class;
const page = document.body.dataset.page;
const dialog = $('#dialog');
const theme = $('#theme');
const calendar = new Intl.DateTimeFormat('en-US', {
  weekday:'long', month:'long', day:'numeric', year:'numeric', timeZone:'Asia/Manila'
});
const clock = new Intl.DateTimeFormat('en-US', {
  timeZone:'Asia/Manila', hour:'2-digit', minute:'2-digit', second:'2-digit', hour12:true
});
function tick() {
  const now = new Date();
  for (const node of all('.campus-time')) {
    node.dateTime = now.toISOString();
    node.textContent = calendar.format(now) + '\n' + clock.format(now).replace(/\s+/g,' ') + ' PHT';
  }
}
tick();
setInterval(tick, 1000);
try { document.documentElement.dataset.theme = localStorage.getItem('theme') || 'light'; } catch {}
theme.onclick = () => {
  const root = document.documentElement;
  root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('theme', root.dataset.theme); } catch {}
};

let noticeTimer;
function notify(message) {
  const toast = $('.toast');
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => toast.hidden = true, 4000);
}
function ask(title, detail, image = '') {
  if (dialog.open) return Promise.resolve(false);
  $('#prompt').textContent = title;
  $('#detail').textContent = detail;
  $('#preview').hidden = !image;
  if (image) $('#preview').src = image;
  $('button[value="cancel"]',dialog).hidden = !!image;
  $('button[value="ok"]',dialog).textContent = image ? 'Close' : 'Confirm';
  dialog.returnValue = '';
  dialog.showModal();
  return new Promise(resolve => dialog.addEventListener('close', () => {
    $('#preview').removeAttribute('src');
    resolve(dialog.returnValue === 'ok');
  }, {once:true}));
}
async function request(url, data) {
  const options = {headers:{Accept:'application/json'}, cache:'no-store'};
  if (data) {
    options.method = 'POST';
    options.body = new URLSearchParams({...data, csrf});
  }
  const response = await fetch(url, options);
  const value = await response.json().catch(() => { throw Error('Server unavailable. Please retry.'); });
  if (!response.ok) throw Error(value.error || 'The request could not be completed.');
  return value;
}
async function busy(button, work) {
  if (button.disabled) return;
  button.disabled = true;
  button.setAttribute('aria-busy', 'true');
  try { await work(); }
  catch (error) { notify(error.message); }
  finally { button.disabled = false; button.removeAttribute('aria-busy'); }
}

if (page === 'management') {
  for (const a of all('nav a[href^="#"]')) a.href='/'+a.hash;
  for (const form of all('.management form[method=post]')) form.onsubmit=async e=>{
    e.preventDefault();
    if (form.dataset.confirm && !await ask(form.dataset.confirm,form.dataset.detail || 'Confirm this operation.')) return;
    const button=$('button',form);
    button.disabled=true;
    button.setAttribute('aria-busy','true');
    form.submit();
  };
}
if (page === 'dashboard') {
  function panel() {
    const link = all('nav a').find(a => a.hash && a.hash === location.hash) || $('nav a');
    for (const a of all('nav a')) a.classList.toggle('active',a === link);
    const target = {'#directory':'#manage','#classes':'#manage','#qr':'#attendance'}[link.hash] || link.hash;
    for (const p of all('.panel')) p.hidden = '#' + p.id !== target;
    if ($('#filters')) $('#filters').hidden = !['#overview','#report','#students','#monitoring'].includes(target);
    if ($('#choose')) $('#choose').hidden = !['#attendance','#manage','#report'].includes(target);
    if (target === '#manage') all('#manage details').forEach((el,i) => el.open = i === ['#manage','#directory','#classes'].indexOf(link.hash));
    if (target === '#attendance') $('#qrControls')?.classList.toggle('focus-qr',link.hash==='#qr');
    $('#title').textContent = link.textContent;
    window.scrollTo(0,0);
  }
  window.addEventListener('hashchange', panel);
  panel();
  $('#course')?.addEventListener('change', e => {
    location.href = '/?class_id=' + e.target.value + location.hash;
  });
  $('#print')?.addEventListener('click', () => window.print());
  for (const form of all('[data-confirm]')) {
    form.onsubmit = async e => {
      e.preventDefault();
      if (await ask(form.dataset.confirm, 'Historical attendance will be preserved.')) form.submit();
    };
  }
}

const register = $('#register');
let current = null;
let deadline = 0;
let updating = false;
const qrMode = !!$('#minutes');
const api = (name, data) => request('/attendance/' + name + '?class_id=' + cid, data);
function updateCount(form) {
  if (form === register && current) {
    const rows = all('.person',form);
    const waiting = rows.filter(row => !current.entries[row.dataset.student]);
    const counts = [rows.length, rows.length-waiting.length,
      rows.filter(row => current.entries[row.dataset.student]?.decision === 'pending').length,
      ...['Present','Late','Absent'].map(mark => all('input[value="'+mark+'"]:checked',form).length),
      waiting.length];
    all('.metrics strong').forEach((el,i) => el.textContent = counts[i]);
    $('#waiting').textContent = waiting.length ? 'No submission · ' +
      waiting.map(row => $('b',row).textContent).join(', ') : 'All students have submitted.';
  }
  $('output',form).value = all(':checked',form).length + ' of ' + all('.choices',form).length + ' marked';
}
for (const form of all('.roll')) {
  updateCount(form);
  form.onchange = e => {
    e.target.closest('.person').dataset.manual = 'yes';
    updateCount(form);
  };
  form.onsubmit = async e => {
    e.preventDefault();
    const button = $('button[type="submit"]', form);
    const activity = form === register ? current : null;
    if (activity?.state === 'open') return notify('Close scanning before saving.');
    const summary = ['Present','Late','Absent'].map(status =>
      status + ' ' + all('input[value="'+status+'"]:checked', form).length).join(' · ');
    const pending = activity ? all('.person',form).filter(row =>
      activity.entries[row.dataset.student]?.decision === 'pending').length : 0;
    const detail = form === register ?
      [form.dataset.course, form.dataset.prof, $('#clock').textContent, $('#location').textContent,
       'Total students ' + all('.person',form).length, summary,
       'Unresolved submissions ' + pending,
       pending ? 'Review pending submissions first.' : activity ? 'Temporary signatures will be deleted.' : ''].join('\n') : summary;
    if (!await ask(form === register ? 'Finalize attendance?' : 'Save corrections?',detail) || pending) return;
    if (!activity) {
      button.disabled = true;
      form.submit();
      return;
    }
    await busy(button, async () => {
      const values = Object.fromEntries(new FormData(form));
      await api('confirm', {...values, key:activity.key, revision:activity.revision});
      location.href = '/?class_id=' + cid + '&saved=1#report';
    });
  };
}
if (new URLSearchParams(location.search).has('saved')) {
  notify('Attendance confirmed and saved.');
  history.replaceState(null,'','/?class_id=' + cid + '#report');
}
$('#absent')?.addEventListener('click', async () => {
  if (current?.state === 'open') return notify('Close scanning first.');
  const remaining = all('.person',register).filter(row => !$(':checked',row) &&
    current?.entries[row.dataset.student]?.decision !== 'pending');
  if (!remaining.length) return notify('No unmarked students outside pending review.');
  if (!await ask('Mark remaining students absent?', remaining.length + ' unmarked students will be marked Absent. Pending reviews are excluded.')) return;
  for (const row of remaining) {
    $('input[value="Absent"]',row).checked = true;
    row.dataset.manual = 'yes';
  }
  updateCount(register);
});
$('#present')?.addEventListener('click', async () => {
  if (!await ask('Mark everyone present?', 'This replaces the current selections. Review before saving.')) return;
  for (const input of all('[value="Present"]', register)) input.checked = true;
  for (const row of all('.person',register)) row.dataset.manual = 'yes';
  updateCount(register);
});

function countdown() {
  if (!current) return;
  const seconds = Math.max(0, Math.ceil((deadline - performance.now())/1000));
  const open = current.state === 'open' && seconds > 0;
  $('#display').hidden = !open;
  $('#address').hidden = !open;
  $('#timer').textContent = open ?
    'Scanning open · ' + Math.floor(seconds/60) + ':' + String(seconds%60).padStart(2,'0') :
    current.state === 'closed' ? 'Scanning closed' : 'QR code expired';
  if (!open && dialog.open && $('#preview').src.includes('/attendance/qr/')) dialog.close();
}
function drawActivity(next) {
  const previous = current;
  current = next;
  if (previous && previous.key !== next?.key) {
    if (register) {
      register.reset();
      for (const row of all('.person',register)) delete row.dataset.manual;
    }
    if (dialog.open) dialog.close();
    $('#qr').removeAttribute('src');
    $('#address').textContent = '';
  }
  $('[data-op=start]').hidden = !!next || !register;
  $('[data-op=start]').disabled = false;
  $('[data-op=regenerate]').hidden = !next;
  $('[data-op=cancel]').hidden = !next;
  $('[data-op=close]').hidden = next?.state !== 'open';
  $('#activity').hidden = !next;
  $('#monitor').hidden = !next;
  $('#cutoff').disabled = !!next;
  if (next) $('#cutoff').value = next.late_after;
  if (register) {
    $('.table-head',register).hidden = !next;
    register.classList.toggle('monitoring',!!next);
  }
  $('#pulse').textContent = '● Live · 3s';
  $('#pulse').className = 'badge approved';
  if ($('#present')) $('#present').hidden = !!next;
  if (next) {
    deadline = performance.now() + next.remaining * 1000;
    countdown();
    if (next.image && next.image !== previous?.image) $('#qr').src = next.image + '?class_id=' + cid;
    $('#address').textContent = next.url;
    const entries = Object.values(next.entries);
    $('#live').textContent = entries.length + ' submitted · ' +
      entries.filter(x => x.decision === 'pending').length + ' pending review';
    if (previous && entries.length > Object.keys(previous.entries).length) notify('New check-in received.');
  }
  if (!register) return;
  for (const row of all('.person',register)) {
    const id = row.dataset.student;
    const item = next?.entries[id];
    $('.evidence',row).hidden = !next;
    $('.review',row).hidden = !item;
    const status = $('.evidence span',row);
    status.textContent = item ? item.decision + ' · ' + item.submitted + ' · Suggested ' + item.suggested : 'Waiting';
    status.className = 'badge ' + (item?.decision || '');
    const thumb = $('.thumb', row);
    if (!item) thumb.removeAttribute('src');
    else if (!thumb.hasAttribute('src') || next.key !== previous?.key)
      thumb.src = '/attendance/signature/' + id + '?class_id=' + cid + '&key=' + next.key;
    if (item && !row.dataset.manual && item.decision !== previous?.entries[id]?.decision) {
      for (const input of all('input', row)) input.checked = item.decision === 'approved' && input.value === item.suggested;
    }
  }
  updateCount(register);
}
async function sync() {
  if (updating) return;
  updating = true;
  try { drawActivity(await api('pending')); }
  catch (error) {
    $('#pulse').textContent = 'Disconnected · retrying';
    $('#pulse').className = 'badge rejected';
    notify(error.message);
  }
  finally { updating = false; }
}
async function operate(op, data = {}) {
  if (updating) return notify('Refreshing the register. Please retry.');
  updating = true;
  try {
    const next = await api(op, {key:current?.key || '', minutes:$('#minutes').value, late_after:$('#cutoff').value, ...data});
    drawActivity(next);
    notify({start:'QR check-in opened.', regenerate:'New code ready. Previous code disabled.',
      cancel:'Activity canceled. Signatures removed.', close:'Scanning closed. Review your register.',
      review:'Review saved. You can adjust the final status.'}[op]);
  } finally { updating = false; }
}
if (qrMode) {
  sync();
  setInterval(() => { if (!document.hidden && !$('#attendance').hidden) sync(); }, 3000);
  setInterval(countdown, 500);
  $('#enlarge').onclick = () => ask($('.register h2').textContent, 'Scan with your phone’s Camera app to check in.', $('#qr').src);
  for (const button of all('[data-op]')) button.onclick = () => busy(button, async () => {
    const op = button.dataset.op;
    if (op === 'start' && !$('#cutoff').reportValidity()) return;
    if (['start','regenerate'].includes(op) && !$('#minutes').reportValidity()) return;
    if (op === 'cancel' && !await ask('Cancel QR attendance?', 'All pending check-ins and signatures will be deleted.')) return;
    if (op === 'regenerate' && !await ask('Replace the QR code?', 'Existing submissions stay available. The old link will stop working.')) return;
    await operate(op);
  });
  for (const button of all('[data-review]')) button.onclick = () => busy(button, async () => {
    const row = button.closest('.person');
    const student = row.dataset.student;
    const decision = button.dataset.review;
    if (decision === 'view') {
      await ask($('b',row).textContent, 'Submitted ' + current.entries[student].submitted,
        '/attendance/signature/' + student + '?class_id=' + cid + '&key=' + current.key);
    } else {
      await operate('review', {student,decision});
    }
  });
}

if (page === 'sign') {
  const number = $('#checkin input'), verified = $('#verified');
  let verifyTimer;
  number.oninput = () => {
    clearTimeout(verifyTimer);
    const value = number.value.trim();
    verified.textContent = '';
    if (!value) return;
    verifyTimer = setTimeout(async () => {
      verified.textContent = 'Checking enrollment…';
      try {
        await request(location.pathname,{verify:'1',number:value});
        if (number.value.trim() === value) verified.textContent = '✓ Active enrollment verified';
      } catch (error) {
        if (number.value.trim() === value) verified.textContent = error.message;
      }
    },650);
  };
  const pad = $('#pad'), ctx = pad.getContext('2d');
  let pointer = null, signed = false;
  function clear() {
    ctx.clearRect(0,0,pad.width,pad.height);
    signed = false;
  }
  $('#clear').onclick = clear;
  function point(e) {
    const rect = pad.getBoundingClientRect();
    return [(e.clientX-rect.left)*pad.width/rect.width,(e.clientY-rect.top)*pad.height/rect.height];
  }
  pad.onpointerdown = e => {
    if (pointer !== null) return;
    pointer = e.pointerId;
    pad.setPointerCapture(pointer);
    ctx.lineWidth = 3.5;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    ctx.beginPath();
    ctx.moveTo(...point(e));
  };
  pad.onpointermove = e => {
    if (e.pointerId !== pointer) return;
    ctx.lineTo(...point(e));
    ctx.stroke();
    signed = true;
  };
  pad.onlostpointercapture = () => pointer = null;
  $('#checkin').onsubmit = e => {
    e.preventDefault();
    if (!signed) return notify('Please sign in the box first.');
    busy($('#checkin button[type=submit]'), async () => {
      await request(location.pathname, {number:$('#checkin input').value, signature:pad.toDataURL('image/png')});
      clear();
      $('#checkin').reset();
      $('#entry').hidden = true;
      $('#receipt').hidden = false;
    });
  };
}

if (page === 'scan') {
  const video = $('#camera'), button = $('#scan'), message = $('#cameraStatus');
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d',{willReadFrequently:true});
  let interval;
  function stop() {
    clearInterval(interval);
    video.srcObject?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
    video.hidden = true;
    button.textContent = 'Scan QR Code';
  }
  function decode(source,width,height) {
    if (!width || !height) return false;
    const scale = Math.min(1, 1400/Math.max(width,height));
    canvas.width = width*scale;
    canvas.height = height*scale;
    ctx.drawImage(source,0,0,canvas.width,canvas.height);
    const pixels = ctx.getImageData(0,0,canvas.width,canvas.height);
    const code = jsQR(pixels.data,canvas.width,canvas.height,{inversionAttempts:'dontInvert'});
    if (!code) return false;
    let url;
    try { url = new URL(code.data); } catch {}
    if (!url || !/^https?:$/.test(url.protocol) || !/^\/check-in\/[\w-]{43}$/.test(url.pathname)) {
      message.textContent = 'Use an AttendTrack class QR code.';
      return true;
    }
    stop();
    message.textContent = 'Opening check-in…';
    location.assign(url.pathname);
    return true;
  }
  const fallback = 'Camera unavailable here. Use your phone’s Camera app or upload a QR photo. Live browser scanning requires HTTPS or a trusted local browser.';
  if (!navigator.mediaDevices?.getUserMedia) {
    button.hidden = true;
    message.textContent = fallback;
  }
  button.onclick = () => busy(button, async () => {
    if (video.srcObject) return stop();
    try {
      video.srcObject = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
      video.hidden = false;
      await video.play();
      button.textContent = 'Stop camera';
      message.textContent = 'Center the code in the frame.';
      interval = setInterval(() => decode(video,video.videoWidth,video.videoHeight),250);
    } catch { stop(); message.textContent = fallback; }
  });
  $('#upload').onchange = async e => {
    stop();
    const file = e.target.files[0];
    if (!file) return;
    e.target.value = '';
    const src = URL.createObjectURL(file);
    try {
      message.textContent = 'Reading image…';
      const image = new Image();
      image.src = src;
      await image.decode();
      if (!decode(image,image.naturalWidth,image.naturalHeight)) message.textContent = 'No QR found. Try a clearer photo.';
    } catch { message.textContent = 'Unable to read that image. Try PNG or JPEG.'; }
    finally { URL.revokeObjectURL(src); }
  };
  window.addEventListener('pagehide',stop);
  document.addEventListener('visibilitychange', () => { if(document.hidden) stop(); });
}
