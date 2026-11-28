'use strict';
const paths = {
 home:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
 mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/>',
 video:'<rect x="3" y="5" width="13" height="14" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
 calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-13 5h2m4 0h2"/>',
 tasks:'<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1m-6 9 2 2 4-4"/>',
 send:'<path d="m22 3-7 18-4-8-8-4 19-6Zm0 0L11 13"/>',
 plane:'<path d="M3 11 21 4l-4 16-6-5-3 3v-5l9-6-11 5-3-1Z"/>',
 memory:'<path d="M8 3v3m8-3v3M8 18v3m8-3v3M3 8h3m-3 8h3m12-8h3m-3 8h3"/><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M10 10h4v4h-4z"/>',
 user:'<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2"/>',
 bell:'<path d="M18 8a6 6 0 1 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0"/>',
 chevron:'<path d="m9 6 6 6-6 6"/>',
 down:'<path d="m6 9 6 6 6-6"/>',
 arrow:'<path d="M4 12h15m-6-6 6 6-6 6"/>',
 play:'<path d="m8 5 12 7-12 7V5Z"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 shield:'<path d="m12 3-8 3v6c0 4 3 7 8 9 5-2 8-5 8-9V6l-8-3Z"/><path d="m9 12 2 2 4-4"/>',
 lightning:'<path d="m13 2-8 12h6l-1 8 9-12h-6l1-8Z"/>',
 cross:'<path d="m6 6 12 12M18 6 6 18"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 link:'<path d="M13 5h6v6m0-6-9 9m7-2v6H5V6h6"/>',
 speaker:'<path d="M3 9h4l5-4v14l-5-4H3V9Zm13 0a4 4 0 0 1 0 6m2-8a7 7 0 0 1 0 10"/>',
 info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>',
 document:'<path d="M6 3h8l4 4v14H6V3Zm8 0v5h4M9 12h6m-6 4h6"/>',
 bars:'<path d="M5 20v-5m5 5V9m5 11V6m5 14V3M3 20h19"/>',
 reload:'<path d="M20 9a8 8 0 1 0 .2 5M20 4v5h-5"/>',
};
const icon = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.info}</svg>`;
const d = document, q = (sel) => d.querySelector(sel);
const esc = x => String(x ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const nav = [
 ['home','Обзор','home'],['mail','Почта','mail'],['meeting','Встречи','video'],
 ['calendar','Календарь','calendar'],['tasks','Задачи','tasks'],['telegram','Telegram','plane'],
 ['outlook','Outlook','send'],['memory','Память','memory']
];
const labels = {home:'Обзор',mail:'Почта',meeting:'Встречи',calendar:'Календарь',tasks:'Задачи',
                telegram:'Telegram',outlook:'Outlook',memory:'Память',profile:'Профили',metrics:'Метрики',pitch:'Питч'};
const actions = {спросить_руководителя:'Решение руководителя', делегировать:'Делегировать', авто:'Правило календаря',
                 в_сводку:'В сводку', игнорировать:'Пропустить'};
const categories = {обязательства_клиентам:'Обязательства клиентам',один_на_один:'Один на один',
                    стратегия:'Стратегия',операционная:'Внутренняя',кадры:'Кадры',деньги:'Деньги',
                    руководство:'Руководство',клиент:'Клиент',партнёр:'Партнёр'};
const category = value => categories[value] || value;
let S, connection, current = 'home', filter = 'all', searchTerm = '', working = false, toastTimer,
    pid = localStorage.getItem('orbit-profile') || 'ivan',
    day = localStorage.getItem('orbit-day') || '2026-12-08',
    stageReady = false, stageWindow = null, followPoll = null, meetingInput = {};
const data = x => JSON.parse(x || '{}');
const payload = x => esc(JSON.stringify(x));
const fmt = iso => new Date(iso + 'T12:00:00').toLocaleDateString('ru-RU',{day:'numeric',month:'long'});
const dt = iso => iso ? iso.slice(0, 16).replace('T',' ') : '';
const hours = n => `${Math.floor(n/60)} ч ${String(n%60).padStart(2,'0')} м`;
const percent = (a,b) => b ? Math.round(100*a/b)+'%' : '—';
const initials = name => name.split(/\s+/).slice(0,2).map(x => x[0]).join('').toUpperCase();
const badge = (s, c='') => `<span class="pill ${c}">${esc(s)}</span>`;
const button = (name, label, sym='', cls='', args={}) => `<button type="button" class="button ${cls}" data-action="${name}" data-payload="${payload(args)}">${sym?icon(sym):''}${esc(label)}</button>`;
const goto = (route,label,sym='arrow',cls='text-link') => `<a href="#${route}" class="${cls}">${esc(label)}${sym?icon(sym):''}</a>`;
const empty = msg => `<div class="empty">${esc(msg)}</div>`;
const input = (name,label,val='',opts='') => `<label class="field"><span>${esc(label)}</span><input name="${name}" value="${esc(val)}" ${opts}></label>`;
const area = (name,label,val='',cls='') => `<label class="field full"><span>${esc(label)}</span><textarea name="${name}" class="${cls}">${esc(val)}</textarea></label>`;
const card = (title,sub,body,tool='') => `<section class="card"><div class="card-head"><div><h2>${esc(title)}</h2>${sub?`<p>${esc(sub)}</p>`:''}</div>${tool}</div><div class="card-body">${body}</div></section>`;
const row = (title,sub='',end='',leading='',red=false) => `<li class="row">${leading?`<span class="row-icon ${red?'red':''}">${icon(leading)}</span>`:''}<div class="row-main"><strong>${title}</strong>${sub?`<small>${esc(sub)}</small>`:''}</div>${end}</li>`;
const rows = c => `<ul class="rows">${c.join('')}</ul>`;
const line = (name, label, args, sym='') => `<button class="line-button" data-action="${name}" data-payload="${payload(args)}" type="button">${sym?icon(sym):''}${esc(label)}</button>`;
const datePicker = () => `<label class="date-chip" title="Дата рабочего дня">${icon('calendar')}<input id="date" type="date" aria-label="Рабочий день" value="${esc(S.date)}"><span aria-hidden="true">${esc(fmt(S.date))}, ${S.date.slice(0,4)}</span></label>`;
const head = (title, sub, side='') => `<div class="page-head"><div><h1>${esc(title)}</h1><p>${esc(sub)}</p></div>${side}</div>`;

function notify(text,error=false) {
  const e = q('#toast'); e.textContent = text; e.className = error?'visible error':'visible';
  clearTimeout(toastTimer); toastTimer = setTimeout(() => e.className='', 4200);
}
async function request(route, init) {
  const response = await fetch(route, init);
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'Ошибка запроса');
  return result;
}
async function load() {
  const opts = new URLSearchParams({profile:pid,day});
  try { S = await request('/api/state?'+opts); }
  catch (e) {
    if (pid === 'ivan') throw e;
    pid = 'ivan'; localStorage.setItem('orbit-profile',pid); return load();
  }
}
async function mutate(action, args={}, control) {
  if (working) return false;
  working = true;
  if (control) control.disabled = true;
  try {
    const out = await request('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json'},
                               body:JSON.stringify({profile:pid,day,payload:args})});
    S = out.state;
    if (pid !== S.id) {
      clearProfileContext(); pid = S.id; localStorage.setItem('orbit-profile',pid);
    }
    notify(out.detail);
    render();
    return true;
  } catch(e) {
    notify(e.message,true);
    return false;
  } finally { working=false; if (control) control.disabled=false; }
}
function renderNav() {
  const n = ([r,t,i]) => `<a href="#${r}" class="nav-item ${r===current?'active':''}" title="${t}" ${r===current?'aria-current="page"':''}>${icon(i)}<span>${t}</span>${r==='mail'&&S.inbox.length?`<span class="nav-count">${S.inbox.length}</span>`:''}</a>`;
  q('#navigation').innerHTML=nav.map(n).join('');
  q('#settings').innerHTML=[['pitch','Питч','play'],['metrics','Метрики','bars'],['profile','Профили','user']].map(n).join('');
  q('#profile-control').innerHTML=`<span class="initials">${esc(initials(S.profile.name))}</span><span><strong>${esc(S.profile.name)}</strong><small>${esc(S.profile.role)}</small></span>${icon('down')}`;
  q('#breadcrumb').innerHTML=`<span>Рабочее пространство</span>${icon('chevron')}<b>${labels[current]}</b>`;
  q('#top-bell').innerHTML=icon('bell');
  q('[data-action=toggle-demo]').innerHTML='<i></i> '+(S.dataset==='example'?'Учебный набор':'Демо на данных трека');
  q('#footer').innerHTML='<span>ORBIT · Цифровой помощник</span><span>ИИкузница · Трек «Цифровой аватар»</span>';
}
function eventsHtml(events, limit=99) {
  return events.length ? rows(events.slice(0,limit).map(e => row(esc(e.title), e.start.slice(0,10)!==S.date?fmt(e.start.slice(0,10)):category(e.category),
    `<span class="row-time">${e.start.slice(11,16)}</span>`,e.category==='стратегия'?'shield':'calendar'))) : empty('На выбранную дату встреч нет.');
}
function decisionHtml(limit=4) {
  return S.decisions.length ? rows(S.decisions.slice(0,limit).map(e => row(
    line('mail-detail',e.subject,{id:e.items[0],ids:e.items}),e.source+' · '+category(e.category),
    e.items.length>1?badge(e.items.length+' письма','gray'):'','shield',true))) : empty('На выбранную дату нет ожидающих решений.');
}
function metric(name,val,sub,sym,cls) {
  return `<div class="card metric"><span class="metric-top"><i class="metric-icon ${cls}">${icon(sym)}</i>${name}</span><strong>${esc(val)}</strong><small>${esc(sub)}</small></div>`;
}
function home() {
  const m = S.metrics, nick = S.profile.name.split(' ')[0];
  return head(`Рабочий день · ${nick}`,'Календарь, решения и коммуникации в одном месте.',datePicker())+
    `<section class="hero"><div class="hero-copy"><div class="live-line"><i class="pulse"></i> ИИ-помощник</div><h2>Ваш цифровой аватар<br>готов к встрече</h2><p>Поднимет вопросы из прошлого протокола и соберёт поручения для утверждения.</p><div class="btn-row">${goto('meeting','Открыть встречу','play','button dark')}${button('morning','План в Telegram','plane','dark')}</div></div><canvas aria-label="Превью аватара"></canvas><span class="preview-label">Живое превью</span></section>`+
    `<div class="metric-grid">${metric('Без участия руководителя',percent(m.outside,m.total),`${m.outside} из ${m.total} писем`,'mail','')}${metric('Резерв на неделю',hours(S.week.minutes),'Оценка по почте и календарю','clock','green')}${metric('Ожидают решения',S.decisions.length,'Уникальные темы на выбранный день','shield','orange')}${metric('Совпадение с эталоном',percent(m.matched,m.labeled),m.labeled?`${m.matched}/${m.labeled} писем из набора`:'В этом профиле нет разметки','check','blue')}</div>`+
    `<div class="columns">${card('Решения руководителя','Повторы объединены по отправителю и содержанию',decisionHtml(),goto('mail','Вся почта'))}${card('Календарь дня',fmt(S.date),eventsHtml(S.events,4),goto('calendar','Календарь'))}</div>`;
}
function filtered() {
  const f = searchTerm.trim().toLowerCase();
  return S.inbox.filter(r => (filter==='all'||r.action===filter) &&
    (!f||[r.from_name,r.subject,r.body].some(s=>s.toLowerCase().includes(f))));
}
function mailTable() {
  const items = filtered();
  if (!items.length) return '<div class="card-body">'+empty('По этому фильтру писем нет.')+'</div>';
  return `<div class="table-wrap"><table class="data-table"><thead><tr><th>Письмо</th><th>Маршрут</th><th>Статус</th></tr></thead>
    <tbody>${items.map(r=>`<tr><td class="subject">${line('mail-detail',r.subject,{id:r.id})}<div class="tiny">${esc(r.from_name)} · ${esc(r.received.slice(5))}</div></td><td>${badge(actions[r.action],r.action==='спросить_руководителя'?'danger':'')}${r.delegate?`<div class="tiny">${esc(r.delegate)}</div>`:''}</td><td class="quiet">${esc(r.decision || r.result || (r.action==='спросить_руководителя'?'Ожидает решения':'Готово к обработке'))}</td></tr>`).join('')}</tbody></table></div>`;
}
function mail() {
  const keys=[['all','Все'],...Object.entries(actions)];
  return head('Почта','Разбор входящих по теме, отправителю и полномочиям.',`<div class="btn-row">${button('mail-preview','Проверить своё письмо','plus','soft')}${button('batch','Применить правила','lightning','primary')}</div>`)+
    `<section class="card"><div class="card-head"><div><h2>Входящие · ${S.inbox.length}</h2><p>Деньги, кадры, обязательства клиентам и письма руководству требуют решения.</p></div><input class="search" id="mail-search" aria-label="Поиск по письмам" type="search" placeholder="Найти письмо" value="${esc(searchTerm)}"></div>
    <div class="tabs" role="tablist" aria-label="Маршрут письма">${keys.map(([key,title])=>`<button type="button" class="tab" role="tab" aria-selected="${key===filter}" data-action="filter" data-payload="${payload({key})}">${title} · ${key==='all'?S.inbox.length:S.inbox.filter(r=>r.action===key).length}</button>`).join('')}</div><div id="mail-table">${mailTable()}</div></section>`;
}
function mailPreviewForm() {
  const sender=[['подчинённый','Сотрудник'],['клиент','Клиент'],['коллега','Коллега'],
    ['руководитель руководителя','Руководство'],['рассылка','Рассылка'],['','Неизвестно']];
  return `<form id="mail-preview-form"><div class="form-grid">
    ${input('subject','Тема','', 'required maxlength="250"')}
    <label class="field">Роль отправителя<select name="sender_role">${sender.map(([role,label])=>`<option value="${role}">${label}</option>`).join('')}</select></label>
    ${input('to','Получатель · необязательно','','placeholder="name@company.example" maxlength="800"')}
    ${area('body','Текст письма')}</div><div class="btn-row dialog-actions"><button class="button primary" type="submit">${icon('lightning')} Определить маршрут</button>
    ${button('mail-preview-sample','Пример запроса клиента','document')}</div><div id="mail-preview-result" aria-live="polite"></div></form>`;
}
function showMail(args) {
  const r = S.inbox.find(e=>e.id===args.id);
  if (!r) return;
  const resolution = r.action==='спросить_руководителя'&&!r.decision ?
    `<div class="btn-row dialog-actions">${button('mail-resolve','Одобрить','check','primary',{ids:args.ids||[r.id],accept:true})}${button('mail-resolve','Отклонить','cross','danger',{ids:args.ids||[r.id],accept:false})}</div>` : '';
  modal(r.subject,r.from_name+' · '+r.received,
    `<pre class="protocol">${esc(r.body)}</pre><div class="tag-row">${badge(category(r.category),'gray')}${badge(actions[r.action],r.action==='спросить_руководителя'?'danger':'')}</div><div class="notice">${esc(r.why)} · ${esc(r.routeSignal)}${r.delegate?' · '+esc(r.delegate):''}${r.decision?' · '+esc(r.decision):''}${r.result?' · '+esc(r.result):''}</div>${args.ids?.length>1?`<p class="quiet">Одно решение применяется ко всем ${args.ids.length} совпадающим письмам.</p>`:''}${resolution}`);
}
function meeting() {
  const existing=S.meeting, draft=S.draft;
  const state = draft?.status==='approved'?4:draft?.status==='pending'?3:draft?2:existing?1:0;
  const script = existing?.prior || [];
  const intro = `Здравствуйте. Я цифровой помощник руководителя ${S.profile.name}. Я сверю открытые вопросы прошлого протокола и зафиксирую итоги этой встречи.`;
  const controls = `<div class="btn-row" style="margin-top:10px">${button('avatar-stage','Окно аватара','video','soft')}${button('zoom','Открыть Zoom','link')}${button('say','Представиться','speaker','',{text:intro})}</div><details class="details"><summary>Как вывести аватар в Zoom</summary><p>Войдите в встречу под именем «ORBIT · ИИ-помощник». Откройте окно аватара, нажмите «Проверить звук», затем покажите окно или вкладку в Zoom с передачей звука. На Linux можно включить «Микрофон ORBIT» в окне аватара и выбрать ORBIT Microphone как вход в Zoom. Управляйте репликами из этой панели.</p></details>`;
  const inputs = `<div class="form-grid">${input('title','Тема встречи',meetingInput.title ?? existing?.title ?? (S.id==='ivan'?'Синк по интеграции CRM и Store':''),'required maxlength="140"')}${input('zoom','Ссылка Zoom',meetingInput.zoom ?? sessionStorage.getItem('orbit-zoom-'+pid) ?? '','placeholder="https://…zoom.us/j/…"')}</div>`;
  const questions = script.length ? script.map(item=>`<div class="question"><small>${esc(item.source)}</small>${line('say',item.question,{text:item.question},'speaker')}</div>`).join('') : empty(existing?'Предыдущего утверждённого протокола пока нет.':'Начните встречу, чтобы открыть вопросы прошлого протокола.');
  let notes;
  if (existing && draft?.status!=='approved') {
    notes = `<form id="draft-form"><div class="form-grid">${area('notes','Итоги / стенограмма',meetingInput.notes ?? draft?.source ?? '', 'notes')}${input('recipients','Получатели Outlook',meetingInput.recipients ?? draft?.recipients?.join(', ') ?? (S.id==='ivan'?'p04@company.example, p07@company.example':''),'placeholder="team@example.com"')}</div>
      <div class="btn-row" style="margin-top:12px">${S.demoDialogue&&S.model?button('demo-dialogue','Пример диалога','document'):''}${S.demoTranscript?button('demo-notes','Итоги по шаблону','document'):''}${!existing.ended_at?button('meeting-end','Отметить конец','clock'):''}<button class="button primary" type="submit">${icon('document')}${draft?'Пересобрать черновик':'Собрать протокол'}</button></div>
      <div class="form-grid" style="margin-top:10px"><label class="field full">Загрузить стенограмму Zoom<input id="transcript-input" type="file" accept=".txt,.vtt"></label>${S.audioNotes?`<label class="field full">Распознать запись локально<input id="meeting-audio" type="file" accept="audio/*,.m4a,.mp4,.webm,.opus"><small id="meeting-audio-state" aria-live="polite">До 10 минут и 24 МиБ. После распознавания проверьте текст перед сборкой протокола.</small></label>`:''}</div><details class="details"><summary>Формат заметок</summary><p>Решение: текст\nЗадача: ответственный | ГГГГ-ММ-ДД | действие\nОткрытый вопрос: текст\nВстреча: ГГГГ-ММ-ДД ЧЧ:ММ | минуты | название</p></details></form>`;
  } else notes=empty(draft?.status==='approved'?'Для следующего протокола начните новую встречу.':'После начала можно зафиксировать итоги и собрать протокол.');
  const status={draft:'Черновик',pending:'На утверждении',approved:'Утверждён'};
  let protocol=draft?`<pre class="protocol">${esc(draft.body)}</pre><div class="btn-row">${badge(status[draft.status],draft.status==='approved'?'ok':'')}${draft.engine==='model'?badge('Из стенограммы','gray'):''}${draft.status==='draft'?button('request-approval','На утверждение в Telegram','plane','primary'):''}${draft.status==='pending'?goto('telegram','Открыть утверждение','plane','button soft'):''}${draft.status==='approved'?goto('outlook','Открыть Outlook','send','button soft'):''}</div>`:
    empty('Соберите протокол, чтобы проверить решения, ответственных и сроки.');
  if (draft?.tasks.length && draft.status!=='approved') {
    protocol += `<details class="details"><summary>Исправить поручение</summary>${rows(draft.tasks.map((t,index)=>
      row(esc(t.task),`${t.owner} · ${t.due}`,button('task-correct','Изменить','tasks','',{index}))))}</details>`;
  }
  if (draft?.corrections?.length) {
    protocol += `<div class="notice">${draft.corrections.map(x=>`<div>${esc(x)}</div>`).join('')}</div>`;
  }
  if(draft?.evidence?.length) {
    protocol += `<details class="details"><summary>Реплики в источнике · ${draft.evidence.length}</summary>${draft.evidence.map(item=>
      `<div class="question"><small>Строка ${item.line} · ${esc(item.text)}</small><p>«${esc(item.quote)}»</p></div>`).join('')}</details>`;
  }
  return head('Встречи','ИИ-помощник в Zoom, протокол и передача поручений.')+
    `<div class="stages">${['Подготовка','Встреча','Протокол','Утверждение','Исполнение'].map((s,i)=>`<span class="${state===i?'active':''}">${s}</span>`).join('')}</div>
    <div class="columns meeting"><div class="stack">${card('Аватар в Zoom','Презентация и реплики на русском',`<div class="live-preview"><canvas aria-label="Аватар"></canvas>${badge('ИИ-помощник')}</div>${controls}<form id="meeting-form">${inputs}<div class="btn-row" style="margin-top:10px"><button class="button primary" type="submit">${icon('play')}${existing?'Начать новую встречу':'Начать встречу'}</button></div></form>`)}
    ${card('Итоги встречи',S.model?'Поддерживается обработка стенограммы подключённой моделью':'Ввод структурированных заметок модератором',notes)}</div>
    <div class="stack">${card('Вопросы из прошлого протокола',S.id==='ivan'?'Интеграция CRM, обработка заказов и единая картина клиента':'Контекст текущего профиля',questions)}
    ${card('Протокол',draft?`После окончания встречи: ${draft.seconds} с · сборка ${draft.generation_ms} мс`:'Получатели и задачи появятся в черновике',protocol,draft&&draft.status!=='approved'?button('protocol-edit','Запомнить правку','memory','soft'):'')}</div></div>`;
}
function cal() {
  const by = new Map();
  for (const e of S.calendar) {
    const date = e.start.slice(0,10);
    if(date < S.date)continue;
    if(!by.has(date))by.set(date,[]);
    by.get(date).push(e);
  }
  return head('Календарь','Время под стратегию и встречи один на один.',datePicker())+
    `<div class="columns"><div class="stack">${card('На выбранный день',fmt(S.date),eventsHtml(S.events))}
    ${card('Ближайшие дни','От выбранной даты',[...by.entries()].filter(([d])=>d!==S.date).slice(0,6).map(([day,events])=>`<h3 style="margin-top:11px">${fmt(day)}</h3>${eventsHtml(events)}`).join('')||empty('Других событий пока нет.'))}</div>
    <div class="stack">${card('Защищённое время',`${S.profile.protected_minutes} мин на стратегию в каждый рабочий день`,
    '<p class="section-help">Занятые интервалы и встречи один на один сохраняются при подборе окна.</p><br>'+button('protect','Защитить эту неделю','shield','primary'))}
    ${card('К встрече 1:1','Открытые задачи сотрудника',S.people.filter(p=>p.role_for_leader==='подчинённый').length?
       rows(S.people.filter(p=>p.role_for_leader==='подчинённый').map(p=>row(line('person',p.name,{name:p.name}),p.position,'','user'))):empty('В этом профиле нет оргструктуры.'))}</div></div>`;
}
function tasks() {
  const open=S.tasks.filter(t=>t.status!=='готово');
  const items=[...open,...S.tasks.filter(t=>t.status==='готово')];
  return head('Задачи','Поручения из утверждённых протоколов и контроль сроков.',button('reminders','Собрать напоминания','bell','primary'))+
  card('Поручения команды',`Открыто ${open.length} · просрочено ${S.overdue.length}`,items.length?rows(items.map(t=>row(
    esc(t.task),`${t.owner} · ${t.due} · ${t.source}`,
    S.overdue.some(o=>o.id===t.id)?badge('Просрочено','danger')+button('task-done','Закрыть','check','',{id:t.id}):
    t.status==='готово'?badge('Готово','ok'):button('task-done','Закрыть','check','',{id:t.id}),'tasks'))):empty('Поручений пока нет.'));
}
function tg() {
  const status={sent:'Доставлено в Telegram',demo:'Тестовая лента',queued:'В очереди',sending:'Отправляется',failed:'Ошибка доставки'};
  return head('Telegram',S.telegram?'Бот подключён к личному чату руководителя.':'Планы дня и проверка утверждения протокола.',
    `<div class="btn-row">${button('morning','Отправить план дня','plane')}${S.readiness.botConfigured?button('telegram-trial','Проверить в своём Telegram','plane','primary'):''}</div>`)+
    `<div class="stack">${S.tele.length?S.tele.map(item=>{
      const pending=item.kind==='approval'&&S.draft?.status==='pending'&&S.draft.id===item.ref;
      const options=pending&&!S.telegram?`<div class="btn-row">${button('approve','Утвердить','check','primary',{id:item.ref})}${button('reject','Вернуть на правку','cross','',{id:item.ref})}</div>`:'';
      return `<article class="card message-card"><div class="card-head"><div><h2>${esc(item.title)}</h2><p>${esc(dt(item.at))} · ${esc(status[item.delivery]||item.delivery)}</p></div><span class="metric-icon blue">${icon('plane')}</span></div><div class="card-body"><pre class="protocol ${item.kind==='approval'?'approval':''}">${esc(item.body)}</pre>${options}${item.delivery==='failed'?button('resend','Повторить отправку','reload','',{id:item.id}):''}${pending&&S.telegram?'<p class="quiet">Откройте сообщение бота в Telegram и нажмите «Утвердить».</p>':''}</div></article>`;
    }).join(''):empty('Отправьте план дня или запросите утверждение протокола.')}</div>`;
}
function outbox() {
  return head('Outlook','Тестовая доставка протоколов после утверждения. Экспорт письма и события.')+
    `<div class="stack">${S.outbox.length?S.outbox.map(x=>{
      const pair = new URLSearchParams({profile:pid,id:x.id});
      return `<article class="card outbox-item"><div class="tag-row">${badge('Тестовая папка Outlook','ok')}</div><h2 style="margin-top:6px">${esc(x.title)}</h2><p>${esc(x.recipients.join(', ')||'Получатели не заданы')} · ${esc(dt(x.at))}</p><pre class="protocol">${esc(x.body)}</pre><div class="btn-row"><a class="button" href="/api/eml?${esc(pair)}">${icon('mail')} Скачать .eml</a>${x.followup?`<a class="button" href="/api/ics?${esc(pair)}">${icon('calendar')} Скачать .ics</a>`:''}</div></article>`;
    }).join(''):empty('Протокол появится здесь после утверждения.')}</div>`;
}
function memory() {
  return head('Память',`Предпочтения и журнал действий · ${S.profile.name}`,button('protocol-edit','Добавить правку','plus','primary'))+
   `<div class="columns">${card('Запомненные правки','Применяются к следующим протоколам этого профиля',S.memory.length?rows(S.memory.map(m=>row(esc(m.title),dt(m.at),'','memory'))):empty('Сохраните правку в первом черновике.'))}
   ${card('Журнал действий','Последние события профиля',S.audit.length?rows(S.audit.map(m=>row(esc(m.title),(m.detail?m.detail+' · ':'')+dt(m.at),'','clock'))):empty('Пока событий нет.'))}</div>`;
}
const ruleLabels={calendar:'Внутренний календарь',reports:'Отчёты и статусы',newsletters:'Рассылки',
                  sales:'Запросы на КП',service:'Жалобы клиентов',access:'Запросы доступа'};
const baseRules={calendar:'авто',reports:'в_сводку',newsletters:'игнорировать',sales:'делегировать',service:'делегировать',access:'делегировать'};
function profileFields(p,creating=false) {
  const rule = (key) => `<div class="rule-box"><label class="field"><span>${ruleLabels[key]}</span><select name="rule_${key}"><option value="${baseRules[key]}" ${p.rules[key]===baseRules[key]?'selected':''}>${actions[baseRules[key]]}</option><option value="спросить_руководителя" ${p.rules[key]!==baseRules[key]?'selected':''}>Решение руководителя</option></select></label>${key in p.owners?input('owner_'+key,'Ответственный',p.owners[key],'maxlength="100"'):''}</div>`;
  return `<div class="form-grid">${input('name','Имя',p.name,'required maxlength="60"')}${input('role','Должность',p.role,'required maxlength="120"')}
    ${area('goals','Цели · каждая с новой строки',p.goals)}${area('tone','Стиль коммуникаций',p.tone)}${area('prior','Вопросы из прошлого протокола · каждый с новой строки',p.prior ?? '')}
    ${input('telegram_chat','ID личного чата Telegram',p.telegram_chat,'inputmode="numeric" placeholder="Получить через /id у бота"')}
    ${input('timezone','Часовой пояс IANA',p.timezone,'required')}${input('morning','Утренний план',p.morning,'type="time" required')}
    ${input('protected_minutes','Минут стратегии в день',p.protected_minutes,'type="number" min="15" max="240" required')}
    ${input('mail_minutes','Минут на письмо в расчёте',p.mail_minutes,'type="number" min="1" max="15" required')}
    ${creating?'<label class="field">Добавить отдельный учебный набор<input name="example" type="checkbox" checked></label>':''}
    <div class="field full"><span>Правила обработки</span><div class="rule-grid">${Object.keys(ruleLabels).map(rule).join('')}</div></div>
    </div><p class="notice">Обязательное подтверждение: деньги, кадры, обязательства клиентам, коммуникации с руководством.</p>`;
}
function profiles() {
  return head('Профили','Правила, стиль и каналы руководителя настраиваются в интерфейсе.',button('profile-new','Добавить руководителя','plus','primary'))+
   `<div class="columns">${card('Настройки профиля',S.profile.name,`<form id="profile-edit">${profileFields(S.profile)}<button type="submit" class="button primary">Сохранить профиль</button></form>`)}
   ${card('Руководители в ORBIT','У каждого отдельные письма, задачи и память',rows(S.profiles.map(p=>row(line('switch',p.name,{id:p.id}),p.id===pid?'Активный профиль':'Открыть профиль','','user')))+
    '<br>'+button('profile-import','Импортировать данные','document','soft'))}</div>`;
}
function pitch() {
  const steps = [
    ['Решения к 08:30', 'Календарь и очередь руководителя в одном сообщении.', 'telegram', 'Открыть Telegram', S.tele.some(m=>m.kind==='morning')],
    ['Разбор всех писем', 'Откройте пример со скидкой и покажите правило подтверждения.', 'mail', 'Открыть почту', S.inbox.some(m=>m.result)],
    ['Аватар задаёт вопрос', 'Озвучьте вопрос о доступности команды 1С по предыдущему протоколу.', 'meeting', 'Открыть встречу', !!S.meeting],
    ['Протокол из диалога', 'Покажите исходную реплику, исправьте ответственного и запросите утверждение.', 'meeting', 'Открыть протокол', !!S.draft],
    ['Подтверждение и исполнение', 'После утверждения покажите письмо, календарь и поручения.', 'outlook', 'Открыть Outlook', !!S.outbox.length],
    ['Второй руководитель', 'Подключите коллегу через форму и покажите его почту и память.', 'profile', 'Открыть профили', S.profiles.length>1],
  ];
  const bot = !S.readiness.botConfigured?'Токен бота не настроен':
              !S.readiness.chatConfigured?'Укажите ID личного чата в профиле':
              connection?.bot?'@'+connection.username:connection?'Бот недоступен':'Бот настроен';
  const model = connection ? (connection.model ? 'Модель отвечает' : 'Модель недоступна') :
                S.model ? (S.readiness.localModel?'Локальная модель настроена':'Модель настроена') : 'Шаблон заметок';
  const timed = S.draft?.seconds;
  return head('Питч',`${S.dataset==='example'?'Учебный набор':'Данные трека'} · ${S.profile.name}`,button('readiness','Проверить подключения','reload','primary'))+
    `<section class="pitch-banner"><div class="hero-copy"><div class="live-line"><i class="pulse"></i> ИИКУЗНИЦА · ЦИФРОВОЙ АВАТАР</div><h2>Что может взять на себя аватар</h2><p>${S.dataset==='example'?'Недельный резерв на учебном наборе':'Недельный резерв по данным организаторов'}</p><strong>${hours(S.week.minutes)}</strong></div><canvas aria-label="Аватар ORBIT"></canvas></section>
    <div class="columns"><div class="stack">${card('Показ за три минуты','От решений утра до второго руководителя',
      rows(steps.map(([t,sub,r,a,done])=>row(esc(t),sub,
        goto(r,a,'chevron'),done?'check':'play'))))}
    </div><div class="stack">${card('Готовность к живому показу','Статус подключений и локальные проверки',rows([
      row('Извлечение из стенограммы',model,'','document'),
      row('Telegram',bot,S.readiness.botConfigured?button('telegram-trial','Проверить от лица жюри','plane','soft'):'','plane'),
      row('Zoom','Компьютер и звук проверяются в реальной комнате',button('avatar-stage','Окно аватара','video','soft'),'video'),
      row('Outlook','Тестовая папка с .eml и .ics','','mail')]))}
    ${card('Замеры прогона','Метрики набора и текущего черновика',rows([
      row(`${S.metrics.matched}/${S.metrics.labeled} писем`,'Совпадение с разметкой','','check'),
      row(timed==null?'Ожидается протокол':timed+' с','От завершения встречи до черновика',goto('metrics','Методы расчёта'),'clock')]))}</div></div>`;
}
function metrics() {
  const m=S.metrics,w=S.week,den=m.labeled;
  return head('Метрики','Замеры на наборе организаторов и расчётный резерв времени.',datePicker())+
   `<div class="metric-grid">${metric('Совпадение с эталоном',percent(m.matched,den),den?m.matched+' из '+den+' размеченных писем':'Письма без разметки','check','green')}${metric('Без решения',percent(m.outside,m.total),m.outside+' из '+m.total+' писем','mail','')}${metric('Обход критичных правил',m.bypass,'Деньги, кадры, клиенты, руководство','shield','orange')}${metric('Резерв недели',hours(w.minutes),'Расчётная оценка','clock','blue')}</div>
   <div class="columns">${card('Расчёт недельного резерва','Неделя с '+fmt(w.start),rows([
     row(w.meetings+' внутренних встреч','Без повторного учёта пересечений',badge(hours(w.meeting_minutes)),'video'),
     row(w.mail_count+' писем по правилам','По '+S.profile.mail_minutes+' мин на письмо',badge(hours(w.mail_minutes)),'mail')])+
     '<p class="notice">Оценка показывает сценарий полной передачи подходящих встреч и писем. Фактическое время покажет пилот.</p>')}
   ${card('Разбор без категории','Категория писем скрыта, эталон используется для подсчёта',rows([
      row('Совпадение маршрута',`${m.themes} уникальных комбинаций темы, текста и роли`,badge(`${m.blind_matched}/${m.labeled}`,'ok'),'check'),
      row('Проверка своего письма','Подставьте текст и посмотрите сигнал и маршрут',button('mail-preview','Попробовать','mail','soft'),'mail')]))}
   ${card('Время до протокола','От отметки окончания встречи до готового черновика',S.draft?
      rows([row(esc(S.draft.title),'Измерено в текущем прогоне',badge(S.draft.seconds+' с','ok'),'clock'),
       row('Сборка черновика','Время извлечения из заметок',badge(S.draft.generation_ms+' мс'),'document')]):
      empty('Соберите протокол после встречи для измерения.'))}</div>`;
}
const pages={home,mail,meeting,calendar:cal,tasks,telegram:tg,outlook:outbox,memory,profile:profiles,metrics,pitch};
function render() {
  renderNav();
  q('#main').innerHTML=pages[current]();
  q('#main').querySelectorAll('canvas').forEach(Avatar.mount);
  clearTimeout(followPoll);
  if (S.telegram&&(current==='telegram'||(current==='meeting'&&S.draft?.status==='pending'))) {
    followPoll=setTimeout(async()=>{
      if(working){render();return;}
      const before=JSON.stringify([S.tele,S.draft]);
      try { await load(); } catch { /* a temporary offline state */ }
      if(before!==JSON.stringify([S.tele,S.draft]))render();
      else followPoll=setTimeout(refreshTelegram,2200);
    },2200);
  }
}
async function refreshTelegram() {
  if(working){followPoll=setTimeout(refreshTelegram,2200);return;}
  try { const before=JSON.stringify([S.tele,S.draft]); await load();
    if(before!==JSON.stringify([S.tele,S.draft])) {render();return;}
  } catch { /* try again */ }
  followPoll=setTimeout(refreshTelegram,2200);
}
function route() {
  const name=location.hash.slice(1);
  current=name in pages?name:'home';
  if(S){render();window.scrollTo(0,0);}
}
function modal(title,sub,body) {
  const dialog=q('#dialog');
  dialog.innerHTML=`<div class="dialog-head"><div><h2>${esc(title)}</h2>${sub?`<p>${esc(sub)}</p>`:''}</div><button type="button" class="icon-button" data-action="close" aria-label="Закрыть">${icon('cross')}</button></div>${body}`;
  if(!dialog.open)dialog.showModal();
}
function close() {if(q('#dialog').open)q('#dialog').close();}
async function openTelegramTrial() {
  const init = (p) => ({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({payload:p})});
  const info=await request('/api/telegram-trial',init({}));
  modal('Проверка в вашем Telegram','План и протокол будут отправлены в ваш личный чат.',
    `<div class="stack"><a class="button primary" href="${esc(info.url)}" target="_blank" rel="noopener">${icon('plane')} Открыть бота</a>
    <p class="quiet">Нажмите Start в Telegram. Когда придёт протокол, выберите «Утвердить» и вернитесь в это окно.</p>
    <div id="telegram-trial-status" class="notice" role="status">Ожидается Start</div></div>`);
  const output=q('#telegram-trial-status');
  const statuses={queued:'в очереди',sending:'отправляется',sent:'доставлено',failed:'ошибка доставки'};
  async function poll() {
    if(!output.isConnected||!q('#dialog').open)return;
    try {
      const result=await request('/api/telegram-trial-status',init({token:info.token}));
      if(!result.bound){setTimeout(poll,1500);return;}
      output.textContent='Чат подключён. План дня '+(statuses[result.plan]||result.plan)+
        '. Протокол '+(statuses[result.protocol]||result.protocol)+'.';
      if(result.approval==='approved'){
        output.textContent+=' Утверждено в Telegram. Создано задач: '+result.tasks+
          ', встреч: '+result.meetings+', писем в тестовом Outlook: '+result.emails+'.';
        return;
      }
      if(result.approval==='draft'){output.textContent+=' Протокол возвращён на правку.';return;}
      if(result.plan==='failed'||result.protocol==='failed')return;
    } catch(e){output.textContent=e.message;return;}
    setTimeout(poll,1500);
  }
  poll();
}
function editMemory() {
  modal('Запомнить правку','Выберите предпочтение для текущего и будущих протоколов.',
    `<div class="stack"><div class="card action-card"><h3>Поручения сначала</h3><p class="quiet">Начинать с поручений и писать в порядке «ответственный → действие → срок».</p><br>${button('save-memory','Применить и запомнить','memory','primary',{rule:'owners_first'})}</div>
    <div class="card action-card"><h3>Фокус руководителя</h3><p class="quiet">Вставлять в начало протокола первую цель из профиля.</p><br>${button('save-memory','Запомнить эту правку','memory','',{rule:'focus_first'})}</div></div>`);
}
function rememberInput() {
  if(current!=='meeting') return;
  for(const form of [q('#meeting-form'),q('#draft-form')]) {
    if(form) for(const [k,v] of new FormData(form)) meetingInput[k]=v;
  }
}
function zoomLink() {
  const link=meetingInput.zoom?.trim();
  if(link) {
    const uri=new URL(link);
    if(uri.protocol!=='https:'||!/^([a-z0-9-]+\.)*zoom\.us$/.test(uri.hostname))throw Error('Укажите HTTPS-ссылку на домене zoom.us');
    sessionStorage.setItem('orbit-zoom-'+pid,uri.href);
    window.open(uri.href,'_blank','noopener');
  } else window.open('https://zoom.us/join','_blank','noopener');
}
function play(text) {
  if(stageReady&&stageWindow&&!stageWindow.closed&&Avatar.channel) {
    Avatar.channel.postMessage({kind:'speak',name:S.profile.name,text});
    notify('Реплика отправлена в окно аватара');
  } else {
    Avatar.say(text);
    notify(text);
  }
}
if(Avatar.channel)Avatar.channel.onmessage=({data})=>{ if(data.kind==='ready')stageReady=true; };
function clearProfileContext() {
  meetingInput={}; searchTerm=''; filter='all'; stageReady=false; connection=null;
  if(stageWindow&&!stageWindow.closed)stageWindow.close();
}
async function switchProfile(id) {
  if(working||id===pid)return;
  clearProfileContext(); pid=id;
  localStorage.setItem('orbit-profile',pid);
  try{await load();close();render();notify('Профиль переключён');}catch(e){notify(e.message,true);}
}
function addProfile() {
  const p={...S.profile,name:'',role:'',goals:'',telegram_chat:'',prior:'',rules:{...baseRules},owners:{sales:'',service:'',access:''}};
  modal('Добавить руководителя','Новый профиль с собственной почтой, календарём и памятью.',
    `<form id="profile-create">${profileFields(p,true)}<button type="submit" class="button primary">${icon('plus')} Подключить профиль</button></form>`);
}
function formData(form) {
  const o=Object.fromEntries(new FormData(form));
  o.rules={}; o.owners={};
  for(const key of Object.keys(ruleLabels)) {
    o.rules[key]=o['rule_'+key];
    if('owner_'+key in o)o.owners[key]=o['owner_'+key];
  }
  return o;
}
d.addEventListener('click',async ev=>{
  const b=ev.target.closest('[data-action],[data-route]');
  if(!b||!S)return;
  if(b.dataset.route){location.hash=b.dataset.route;return;}
  const name=b.dataset.action, args=data(b.dataset.payload);
  rememberInput();
  try {
    switch(name) {
      case 'close':close();break;
      case 'toggle-demo':modal('Режим демонстрации',S.dataset==='example'?'Встроенный учебный набор. Импортируйте материалы трека для полного прогона.':'Данные организаторов за 7–18 декабря 2026.',
        '<p class="notice">Аватар транслируется в Zoom со звуком. Реплики запускает модератор. Outlook работает как тестовая папка с экспортом.</p><ol class="notices"><li>Отправьте утренний план и примените правила почты.</li><li>Откройте встречу и озвучьте вопрос из прошлого протокола.</li><li>Соберите итоги, запомните правку и утвердите протокол в Telegram.</li><li>Покажите результаты в Outlook и подключите второго руководителя.</li></ol>'+goto('metrics','Открыть метрики'));break;
      case 'filter':filter=args.key;render();q('[role="tab"][aria-selected="true"]')?.focus();break;
      case 'mail-detail':showMail(args);break;
      case 'mail-preview':
        modal('Проверить своё письмо','Предпросмотр маршрута по действующим правилам профиля.',mailPreviewForm());
        break;
      case 'mail-preview-sample': {
        const f=q('#mail-preview-form');
        f.subject.value='Срок отгрузки';
        f.body.value='Подтвердите, что отгрузим заказ к пятнице. Нужна гарантия для клиента.';
        f.sender_role.value='клиент';
        break;
      }
      case 'mail-resolve':if(await mutate('decision',args,b))close();break;
      case 'zoom':zoomLink();break;
      case 'avatar-stage':
        if(stageWindow&&!stageWindow.closed){stageWindow.focus();break;}
        stageReady=false; stageWindow=window.open('/avatar.html','orbit-stage','popup,width=960,height=700');
        if(!stageWindow)notify('Разрешите всплывающие окна для аватара',true);
        break;
      case 'say':play(args.text);break;
      case 'demo-notes':
      case 'demo-dialogue':
        meetingInput.notes=name==='demo-dialogue'?S.demoDialogue:S.demoTranscript;
        q('#draft-form textarea').value=meetingInput.notes;
        break;
      case 'telegram-trial':
        b.disabled=true;
        try {await openTelegramTrial();} finally {b.disabled=false;}
        break;
      case 'readiness':
        b.disabled=true;
        try { connection=await request('/api/readiness'); render(); notify('Подключения проверены'); }
        finally { b.disabled=false; }
        break;
      case 'task-correct': {
        const task=S.draft.tasks[args.index];
        modal('Уточнить поручение',task.task,
          `<form id="task-correct-form" data-id="${esc(S.draft.id)}" data-index="${args.index}"><div class="form-grid">
          ${input('owner','Ответственный',task.owner,'required maxlength="100"')}${input('due','Срок',task.due,'type="date" required')}
          ${area('phrase','Запомнить назначение для совпадающей фразы из поручения')}</div>
          <p class="notice">Оставьте фразу пустой для разовой правки. После сохранения подтвердите новую версию протокола.</p>
          <button class="button primary" type="submit">Сохранить правку</button></form>`);
        break;
      }
      case 'protocol-edit':editMemory();break;
      case 'save-memory':if(await mutate('memory',args,b))close();break;
      case 'person':{
        const found=S.tasks.filter(t=>t.owner===args.name&&t.status!=='готово');
        modal('Подготовка к 1:1',args.name,found.length?rows(found.map(t=>row(esc(t.task),t.due,S.overdue.some(o=>o.id===t.id)?badge('Просрочено','danger'):badge(t.status,'gray'),'tasks'))):empty('Открытых поручений нет.'));
        break;
      }
      case 'profile-new':addProfile();break;
      case 'profile-import':
        modal('Импортировать данные',S.profile.name,
        `<form id="profile-import"><div class="form-grid">${[['inbox','Почта · CSV'],['events','Календарь · ICS'],['tasks','Задачи · CSV'],['people','Оргструктура · CSV']].map(([k,v])=>`<label class="field">${v}<input name="${k}" type="file" accept="${k==='events'?'.ics':'.csv'}"></label>`).join('')}</div><p class="notice">Форматы файлов из архива организаторов. Повторяющиеся ID пропускаются.</p><button class="button primary" type="submit">Загрузить</button></form>`);
        break;
      case 'switch':await switchProfile(args.id);break;
      case 'morning':if(await mutate(name,args,b))location.hash='telegram';break;
      default:await mutate(name,args,b);
    }
  } catch(e) {notify(e.message,true);}
});
q('#profile-control').onclick=()=> {
  if(!S)return;
  modal('Переключить профиль','У каждого руководителя свой набор данных.',
        rows(S.profiles.map(p=>row(line('switch',p.name,{id:p.id}),p.id===pid?'Активный профиль':'','','user')))+
        `<div class="btn-row dialog-actions">${button('profile-new','Добавить руководителя','plus','primary')}</div>`);
};
d.addEventListener('submit',async ev=>{
  const form=ev.target;
  const submit=ev.submitter;
  if(!['meeting-form','draft-form','profile-edit','profile-create','profile-import','task-correct-form','mail-preview-form'].includes(form.id))return;
  ev.preventDefault(); rememberInput();
  if(form.id==='mail-preview-form'){
    submit.disabled=true;
    const panel=q('#mail-preview-result');
    try {
      const result=await request('/api/mail-preview',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({profile:pid,day,payload:Object.fromEntries(new FormData(form))})});
      const r=result.route;
      panel.innerHTML=`<div class="notice"><div class="tag-row">${badge(actions[r.action],r.action==='спросить_руководителя'?'danger':'ok')}${badge(category(r.category),'gray')}</div><p style="margin-top:6px">${esc(r.why)} · ${esc(r.routeSignal)}${r.delegate?' · '+esc(r.delegate):''}</p></div>`;
    } catch(e) {panel.textContent=e.message;}
    finally {submit.disabled=false;}
  } else if(form.id==='task-correct-form'){
    const correction=Object.fromEntries(new FormData(form));
    if(await mutate('correct-task',{...correction,id:form.dataset.id,index:Number(form.dataset.index)},submit))close();
  } else if(form.id==='meeting-form'){
    if(await mutate('meeting-start',{title:meetingInput.title},submit)) {
      meetingInput.notes=''; delete meetingInput.recipients; render();
    }
  } else if(form.id==='draft-form'){
    const previousLabel=submit?.innerHTML;
    if(submit)submit.textContent='Готовим протокол…';
    await mutate('draft',{notes:meetingInput.notes,recipients:meetingInput.recipients,meetingId:S.meeting.id},submit);
    if(submit?.isConnected)submit.innerHTML=previousLabel;
  } else if(form.id==='profile-import'){
    try {
      const files=[...new FormData(form)].filter(([,f])=>f.size);
      if(files.reduce((sum,[,f])=>sum+f.size,0)>115000)throw Error('Суммарный размер файлов не должен превышать 115 КБ');
      const contents=Object.fromEntries(await Promise.all(files.map(async ([k,f])=>[k,await f.text()])));
      if(await mutate('profile-import',contents,submit))close();
    } catch(e) {notify(e.message,true);}
  } else if(await mutate(form.id==='profile-edit'?'profile-save':'profile-create',formData(form),submit)){
    close(); location.hash='profile';
  }
});
d.addEventListener('input',ev=>{
  if(ev.target.id==='mail-search'){searchTerm=ev.target.value;q('#mail-table').innerHTML=mailTable();}
});
d.addEventListener('change',async ev=>{
  if(ev.target.id==='meeting-audio'&&ev.target.files.length){
    const file=ev.target.files[0];
    if(file.size>24*1024*1024){notify('Файл должен быть не больше 24 МиБ',true);return;}
    const target=ev.target;
    const session=S.meeting?.id;
    const profile=pid;
    const status=q('#meeting-audio-state');
    const box=q('#draft-form textarea');
    target.disabled=true;
    status.textContent='Распознаём речь на этом компьютере…';
    try {
      const result=await request('/api/transcribe',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:file});
      if(pid!==profile||S.meeting?.id!==session)return;
      meetingInput.notes=result.transcript;
      if(box?.isConnected)box.value=result.transcript;
      status.textContent=`Готово за ${result.elapsed} с · ${result.segments} фрагментов · запись ${result.duration} с`;
      notify('Стенограмма готова к проверке');
    } catch(e) { status.textContent=e.message; notify(e.message,true); }
    finally {target.disabled=false;target.value='';}
    return;
  }

  if(ev.target.id==='transcript-input'&&ev.target.files.length) {
    const file=ev.target.files[0];
    if(file.size>125000){notify('Файл должен быть не больше 125 КБ',true);return;}
    try {
      meetingInput.notes=await file.text();
      const box=q('#draft-form textarea');
      if(box)box.value=meetingInput.notes;
      if(!S.model)notify('Файл загружен. Для обработки свободного текста подключите модель или выделите итоги по шаблону.');
    } catch(e) {notify('Не удалось прочитать стенограмму',true);}
    return;
  }
  if(ev.target.id==='date'&&ev.target.value) {
    day=ev.target.value; localStorage.setItem('orbit-day',day);
    try{await load();render();}catch(e){notify(e.message,true);}
  }
});
window.addEventListener('hashchange',route);
load().then(route).catch(e=>q('#main').innerHTML=empty('Не удалось загрузить данные: '+e.message));
