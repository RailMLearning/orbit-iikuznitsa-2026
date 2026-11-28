#!/usr/bin/env python3
import argparse
import base64
import hmac
import copy
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from domain import (ACTION_LABELS, DEMO_DAY, DEMO_PRIOR, DEMO_TRANSCRIPT, ROOT, RULES,
                    conflict, evaluate, import_records, parse_notes, protect, render_protocol, route_mail,
                    seed, weekly)
from voice import (microphone_available, microphone_ready, relay_to_microphone,
                   speech, start_microphone, stop_microphone)
from transcript import DEMO_DIALOGUE, canonical, extract
import audio_notes

def load_config():
    env = ROOT / '.env'
    allowed = {'ORBIT_TELEGRAM_TOKEN', 'ORBIT_MODEL_URL', 'ORBIT_MODEL', 'ORBIT_MODEL_KEY', 'ORBIT_SCHEDULE',
               'ORBIT_PUBLIC_HOST', 'ORBIT_DEMO_PASSWORD', 'ORBIT_REVIEW_TELEGRAM'}
    if env.exists() and os.environ.get('ORBIT_IGNORE_ENV') != '1':
        for line in env.read_text(encoding='utf-8').splitlines():
            key, sep, value = line.partition('=')
            if sep and key.strip() in allowed:
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_config()
DB = ROOT / 'data' / os.environ.get('ORBIT_DB_FILE', 'orbit.sqlite3')
TELEGRAM_TOKEN = os.environ.get('ORBIT_TELEGRAM_TOKEN', '')
LOCAL_MODEL = os.environ.get('ORBIT_LOCAL_MODEL') == '1'
MODEL_URL = os.environ.get('ORBIT_MODEL_URL', '').rstrip('/') or ('http://127.0.0.1:8769/v1' if LOCAL_MODEL else '')
MODEL = os.environ.get('ORBIT_MODEL', '') or ('orbit-local' if LOCAL_MODEL and MODEL_URL == 'http://127.0.0.1:8769/v1' else '')
MODEL_KEY = os.environ.get('ORBIT_MODEL_KEY', '')
SCHEDULE = os.environ.get('ORBIT_SCHEDULE', '') == '1'
WEB = ROOT / 'web'
PUBLIC_HOST = os.environ.get('ORBIT_PUBLIC_HOST', '')
DEMO_PASSWORD = os.environ.get('ORBIT_DEMO_PASSWORD', '')
REVIEW_TELEGRAM = os.environ.get('ORBIT_REVIEW_TELEGRAM') == '1'


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


@contextmanager
def database(write=False):
    db = sqlite3.connect(DB, timeout=15)
    try:
        if write:
            db.execute('BEGIN IMMEDIATE')
        yield db
        if write:
            db.commit()
    finally:
        db.close()


def setup():
    DB.parent.mkdir(exist_ok=True)
    with database(True) as db:
        db.execute('CREATE TABLE IF NOT EXISTS profiles (id TEXT PRIMARY KEY, state TEXT NOT NULL)')
        db.execute('''CREATE TABLE IF NOT EXISTS telegram_trials (
            token TEXT PRIMARY KEY, profile_id TEXT UNIQUE NOT NULL, opened REAL NOT NULL, bound INTEGER NOT NULL DEFAULT 0)''')
        if not db.execute('SELECT 1 FROM profiles LIMIT 1').fetchone():
            save(db, 'ivan', seed())


def load(db, profile_id):
    row = db.execute('SELECT state FROM profiles WHERE id = ?', (profile_id,)).fetchone()
    if not row:
        raise ValueError('Профиль не найден')
    return json.loads(row[0])


def save(db, profile_id, state):
    db.execute('INSERT INTO profiles VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET state=excluded.state',
               (profile_id, json.dumps(state, ensure_ascii=False)))


def audit(state, title, detail=''):
    state['audit'].append(dict(at=now(), title=title, detail=detail))


def message(state, title, body, kind, ref=None):
    item = dict(id=uuid.uuid4().hex[:12], at=now(), title=title, body=body, kind=kind, ref=ref,
                delivery='queued' if TELEGRAM_TOKEN and state['profile']['telegram_chat'] else 'demo',
                chat=state['profile']['telegram_chat'])
    state['tele'].append(item)
    return item


def day_view(state, day, cutoff=None):
    rows, metrics = evaluate(state)
    iso = day.isoformat()
    todays = [e for e in state['events'] if e['start'][:10] == iso]
    due = [t for t in state['tasks'] if t['status'] not in ('готово', 'выполнена') and
           (t['due'] < iso or t['status'] == 'просрочена')]
    decisions = {}
    for row in rows:
        if (row['received'][:10] <= iso and (not cutoff or row['received'] <= cutoff)
                and row['action'] == 'спросить_руководителя' and not row['decision']):
            decisions.setdefault((row['from_email'], row['subject'], row['body']), []).append(row)
    digest = sorted(decisions.values(), key=lambda group: group[0]['received'])
    return sorted(todays, key=lambda e: e['start']), due, digest, rows, metrics


def morning(state, day):
    cutoff = day.isoformat() + ' ' + state['profile']['morning']
    agenda, due, digest, rows, _ = day_view(state, day, cutoff)
    lines = ['План на ' + day.strftime('%d.%m'), state['profile']['goals'].splitlines()[0]
             if state['profile']['goals'].strip() else '', '', 'Календарь']
    lines += [f"{e['start'][11:16]} · {e['title']}" for e in agenda]
    if not agenda:
        lines.append('Встреч нет')
    lines += ['', f'Ваши решения к {state["profile"]["morning"]} · {len(digest)}']
    lines += [f"• {g[0]['subject']}" + (f' · {len(g)} писем' if len(g) > 1 else '') for g in digest[:10]]
    if len(digest) > 10:
        lines.append(f'Ещё {len(digest) - 10} тем в очереди решений')
    reports = list(dict.fromkeys(r['subject'] for r in rows
                  if r['received'] <= cutoff and r['received'][:10] == day.isoformat() and r['action'] == 'в_сводку'))
    if reports:
        lines += ['', 'Статусы', *('• '+subject for subject in reports[:6])]
    if due:
        lines += ['', f'Просрочено задач · {len(due)}']
    item = message(state, 'Утренний план', '\n'.join(lines), 'morning')
    audit(state, 'Подготовлен утренний план', day.isoformat())
    return item


def reminders(state, day):
    _, overdue, _, _, _ = day_view(state, day)
    due = [t for t in state['tasks'] if t['due'] == day.isoformat() and
           t['status'] not in ('готово', 'выполнена') and t not in overdue]
    fresh = [t for t in overdue + due if not state['reminders'].get(day.isoformat() + '/' + t['id'])]
    if fresh:
        for task in fresh:
            state['reminders'][day.isoformat() + '/' + task['id']] = True
        message(state, 'Контроль сроков', '\n'.join(f"• {t['owner']} · {t['task']} · {t['due']}"
                for t in fresh), 'reminder')
        audit(state, 'Подготовлено напоминание', f'Задач: {len(fresh)}')
    return len(fresh)


def batch_mail(state):
    rows, _ = evaluate(state)
    count = 0
    for row in rows:
        if row['id'] in state['mail_results'] or row['action'] == 'спросить_руководителя':
            continue
        detail = ACTION_LABELS[row['action']]
        if row['delegate']:
            detail = 'Маршрут: ' + row['delegate']
            if row['category'] == 'доступы':
                detail += ' · ожидание кадрового решения'
        if row['action'] == 'авто':
            detail = ('Внутренняя планёрка подтверждена в тестовом журнале'
                      if 'планёрк' in row['subject'].lower() else 'Требуется проверить дату и название встречи')
            if 'перенос' in row['subject'].lower():
                key = (date.fromisoformat(row['received'][:10]) - timedelta(
                    days=date.fromisoformat(row['received'][:10]).weekday()) + timedelta(days=2)).isoformat()
                a, b = key + 'T11:00', key + 'T12:00'
                requested = next((e for e in state['events'] if
                                  e['title'] == 'Статус e-commerce' and
                                  e['start'][:10] == (date.fromisoformat(key)-timedelta(days=2)).isoformat()), None)
                hit = conflict(state['events'], a, b, requested['id'] if requested else None)
                if hit:
                    detail = 'Перенос приостановлен · конфликт: ' + hit['title']
                elif requested:
                    requested.update(start=a, end=b)
                    detail = 'Статус e-commerce перенесён на ' + key + ' в 11:00'
                else:
                    detail = 'Перенос не применён · встреча уже перенесена или отсутствует'
        state['mail_results'][row['id']] = detail
        count += 1
    audit(state, 'Правила почты применены', f'Обработано писем: {count}')
    return count


def draft_protocol(state, notes, title, recipients, extracted):
    meeting = state['meeting']
    if not meeting:
        raise ValueError('Сначала начните встречу')
    if state['draft'] and state['draft']['status'] == 'approved':
        raise ValueError('Начните новую встречу, чтобы создать следующий протокол')
    stamp = now()
    ended = meeting.get('ended_at') or stamp
    meeting['ended_at'] = ended
    ids = {part.strip().lower() for part in re.split(r'[,;\n]', recipients) if part.strip()}
    if len(ids) > 20 or any(not re.fullmatch(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', x) for x in ids):
        raise ValueError('Введите корректные адреса получателей через запятую')
    draft = dict(extracted, id=uuid.uuid4().hex[:12], title=title, recipients=sorted(ids),
                 status='draft', created=stamp, source=notes, seconds=max(0, int(
                     (datetime.fromisoformat(stamp)-datetime.fromisoformat(ended)).total_seconds())))
    draft['corrections'] = []
    for task in draft['tasks']:
        baseline = canonical(task['owner'])
        rules = [m for m in state['memory'] if m['rule'] == 'task_owner' and
                 canonical(m['phrase']) in canonical(task['task']) and canonical(m['from']) == baseline]
        if rules:
            rule = rules[-1]
            draft['corrections'].append(f"Память профиля: {task['owner']} → {rule['to']} · {task['task']}")
            task['owner'] = rule['to']
    draft['body'] = render_protocol(draft, state['profile'], state['memory'])
    state['draft'] = draft
    audit(state, 'Черновик протокола готов', title)
    return draft


def request_approval(state):
    draft = state['draft']
    if not draft or draft['status'] != 'draft':
        raise ValueError('Для отправки нужен новый черновик')
    if not draft['recipients']:
        raise ValueError('Укажите хотя бы одного получателя протокола')
    if len(approval_preview(draft)) > 3600:
        raise ValueError('Сократите протокол, чтобы руководитель мог прочитать полный текст в Telegram')
    draft['status'] = 'pending'
    message(state, 'Протокол на утверждение', approval_preview(draft), 'approval', draft['id'])
    audit(state, 'Запрошено утверждение', draft['title'])


def approval_preview(draft):
    return (draft['body'] + '\n\nПолучатели · ' + ', '.join(draft['recipients'])
            if draft['recipients'] else draft['body'] + '\n\nПолучатели не указаны')


def approve(state, ref, channel):
    draft = state['draft']
    if not draft or draft['id'] != ref or draft['status'] != 'pending':
        raise ValueError('Эта версия протокола уже обработана или устарела')
    followup = draft['followup']
    hit = conflict(state['events'], followup['start'], followup['end']) if followup else None
    if hit:
        raise ValueError('Время занято: ' + hit['title'] + '. Исправьте дату встречи в черновике.')
    draft['status'] = 'approved'
    draft['approved_at'] = now()
    for index, task in enumerate(draft['tasks']):
        state['tasks'].append(dict(task, id=ref + f'-{index+1}', status='новая', source=draft['title']))
    if followup:
        state['events'].append(dict(followup, id=ref + '-event'))
    state['outbox'].append(dict(id=ref, title=draft['title'], body=draft['body'], recipients=draft['recipients'],
                                at=now(), followup=followup, timezone=state['profile']['timezone']))
    audit(state, 'Утверждено · ' + channel, draft['title'])
    message(state, 'Протокол утверждён', f"{len(draft['tasks'])} поручения в задачах. "
            + ('Контрольная встреча в календаре. ' if followup else '')
            + 'Письмо готово в тестовой папке Outlook.', 'receipt')


def edit_rule(state, rule, title):
    if rule not in {'owners_first', 'focus_first'}:
        raise ValueError('Выберите правило')
    if any(m['rule'] == rule for m in state['memory']):
        return
    state['memory'].append(dict(rule=rule, title=title, at=now()))
    draft = state['draft']
    if draft and draft['status'] in ('draft', 'pending'):
        if draft['status'] == 'pending':
            draft.update(status='draft', id=uuid.uuid4().hex[:12])
        draft['body'] = render_protocol(draft, state['profile'], state['memory'])
    audit(state, 'Правило сохранено', title)


def correct_task(state, payload):
    draft = state['draft']
    if not draft or draft['id'] != payload.get('id') or draft['status'] == 'approved':
        raise ValueError('Версия черновика устарела')
    index = payload.get('index')
    if type(index) is not int or not 0 <= index < len(draft['tasks']):
        raise ValueError('Поручение отсутствует')
    task = draft['tasks'][index]
    owner, due = str(payload.get('owner','')).strip(), str(payload.get('due','')).strip()
    if not owner or len(owner) > 100:
        raise ValueError('Укажите ответственного')
    date.fromisoformat(due)
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', due):
        raise ValueError('Введите срок в формате ГГГГ-ММ-ДД')
    old_owner, old_due = task['owner'], task['due']
    if (old_owner, old_due) == (owner, due):
        raise ValueError('Измените ответственного или срок')
    phrase = str(payload.get('phrase','')).strip()
    if phrase:
        if (canonical(old_owner) == canonical(owner) or len(phrase) < 7 or
                len(phrase) > 100 or canonical(phrase) not in canonical(task['task'])):
            raise ValueError('Для запоминания смените ответственного и укажите фразу из текста поручения от 7 до 100 символов')
        title = f'Для «{phrase}» · {old_owner} → {owner}'
        state['memory'].append(dict(rule='task_owner', title=title, phrase=phrase, at=now(),
                                    **{'from':old_owner,'to':owner}))
    task.update(owner=owner, due=due)
    draft.setdefault('corrections', []).append(
        f"Правка руководителя: {old_owner} · {old_due} → {owner} · {due} · {task['task']}")
    draft.update(id=uuid.uuid4().hex[:12], status='draft')
    draft['body'] = render_protocol(draft, state['profile'], state['memory'])
    audit(state, 'Уточнено поручение', task['task'])


def sanitized_profile(raw, prev):
    profile = copy.deepcopy(prev)
    for key, n in (('name', 60), ('role', 120), ('goals', 2000), ('tone', 700),
                   ('telegram_chat', 25), ('timezone', 64), ('morning', 5)):
        if key in raw:
            profile[key] = str(raw[key]).strip()[:n]
    if not profile['name'] or not profile['role']:
        raise ValueError('Заполните имя и должность')
    if profile['telegram_chat'] and not re.fullmatch(r'[1-9]\d{3,19}', profile['telegram_chat']):
        raise ValueError('Telegram ID должен быть ID личного чата')
    try:
        ZoneInfo(profile['timezone'])
        datetime.strptime(profile['morning'], '%H:%M')
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError('Проверьте часовой пояс IANA и время утреннего плана') from exc
    if not re.fullmatch(r'\d{2}:\d{2}', profile['morning']):
        raise ValueError('Время должно быть в формате ЧЧ:ММ')
    for k, allowed in {'calendar': {'авто'}, 'reports': {'в_сводку'}, 'newsletters': {'игнорировать'},
                       'sales': {'делегировать'}, 'service': {'делегировать'}, 'access': {'делегировать'}}.items():
        if k in raw.get('rules', {}):
            val = raw['rules'][k]
            profile['rules'][k] = val if val in allowed else 'спросить_руководителя'
        if k in raw.get('owners', {}) and k in profile['owners']:
            profile['owners'][k] = str(raw['owners'][k]).strip()[:100]
    if 'prior' in raw:
        profile['prior'] = str(raw['prior']).strip()[:3600]
    for key, lo, hi in [('mail_minutes', 1, 15), ('protected_minutes', 15, 240)]:
        if key in raw:
            profile[key] = max(lo, min(hi, int(raw[key])))
    return profile


def new_profile(raw, day):
    state = seed()
    profile = state['profile']
    profile.update(name='', role='', goals='', telegram_chat='', prior='', owners={'sales': '', 'service': '', 'access': ''})
    state['profile'] = sanitized_profile(raw, profile)
    state.update(inbox=[], events=[], tasks=[], people=[])
    if raw.get('example'):
        title = state['profile']['role']
        now_text = day.isoformat()
        owner = state['profile']['owners']['sales'] or 'Руководитель группы'
        messages = [('r01', 'Требуется согласовать новый бюджет', 'деньги', 'Нужно согласовать увеличение бюджета.'),
                    ('r02', 'Еженедельный статус подразделения', 'статус', 'Показатели в рамках плана.'),
                    ('r03', 'Подтвердите участие в планёрке', 'календарь', 'Планёрка в 10:00.'),
                    ('r04', 'Обновления вендора', 'рассылка', 'Новостная подборка.')]
        state['inbox'] = [dict(id=i, subject=s, category=c, body=b, received=now_text+' 08:10',
                               sender_role='подчинённый', from_name=owner, from_email='team@demo.example')
                          for i,s,c,b in messages]
        state['events'] = [dict(id='new-e1', start=now_text+'T10:00', end=now_text+'T10:30',
                                title='Планёрка · ' + title, category='операционная')]
        state['tasks'] = [dict(id='new-t1', owner=owner, due=(day+timedelta(days=1)).isoformat(),
                               task='Подготовить сводку по подразделению', status='новая', source='Демо профиля')]
    audit(state, 'Профиль подключён')
    return state


def normal_profile_id(pid):
    if not isinstance(pid, str) or pid.startswith('jury-'):
        raise ValueError('Профиль не найден')
    return pid


def view(db, pid, day):
    state = load(db, normal_profile_id(pid))
    events, overdue, digest, rows, metrics = day_view(state, day)
    return dict(profile=state['profile'], id=pid, demoDay=DEMO_DAY, date=day.isoformat(),
                profiles=[dict(id=i, name=json.loads(s)['profile']['name']) for i,s in db.execute("SELECT id,state FROM profiles WHERE id NOT LIKE 'jury-%'")],
                inbox=rows, metrics=metrics, week=weekly(state, day, rows), events=events,
                calendar=sorted(state['events'], key=lambda e: e['start']), overdue=overdue,
                decisions=[dict(items=[r['id'] for r in g], subject=g[0]['subject'],
                                source=g[0]['from_name'], category=g[0]['category']) for g in digest],
                tasks=state['tasks'], people=state['people'], memory=state['memory'], draft=state['draft'],
                tele=list(reversed(state['tele'])), outbox=list(reversed(state['outbox'])),
                audit=list(reversed(state['audit'][-30:])), meeting=state['meeting'],
                demoTranscript=DEMO_TRANSCRIPT if pid == 'ivan' else '',
                demoDialogue=DEMO_DIALOGUE if pid == 'ivan' else '',
                telegram=bool(TELEGRAM_TOKEN and state['profile']['telegram_chat']),
                dataset=state.get('dataset','track' if (ROOT/'materials'/'dataset'/'inbox.csv').exists() else 'example'),
                model=bool(MODEL_URL and MODEL), audioNotes=audio_notes.available(),
                readiness=dict(botConfigured=bool(TELEGRAM_TOKEN), chatConfigured=bool(state['profile']['telegram_chat']),
                               localModel=bool(MODEL_URL and urlparse(MODEL_URL).hostname in ('127.0.0.1', 'localhost'))))


def telegram(method, payload=None, timeout=25):
    request = Request('https://api.telegram.org/bot' + TELEGRAM_TOKEN + '/' + method,
                      json.dumps(payload or {}).encode(), {'Content-Type': 'application/json'})
    with urlopen(request, timeout=timeout) as response:
        result = json.load(response)
    if not result.get('ok'):
        raise RuntimeError('Telegram отклонил запрос')
    return result['result']



def create_telegram_trial():
    if not TELEGRAM_TOKEN:
        raise ValueError('Тестовый бот пока не подключён')
    with database() as db:
        if db.execute('SELECT COUNT(*) FROM telegram_trials WHERE opened>?', (time.time()-60,)).fetchone()[0] >= 15:
            raise ValueError('Слишком много новых проверок. Повторите через минуту.')
    try:
        bot = telegram('getMe', timeout=5)['username']
    except (OSError, KeyError, RuntimeError) as exc:
        raise ValueError('Тестовый бот недоступен') from exc
    if not re.fullmatch(r'[A-Za-z0-9_]{5,32}', bot):
        raise ValueError('Имя бота не прочитано')
    token = secrets.token_urlsafe(18)
    profile_id = 'jury-' + uuid.uuid4().hex[:12]
    with database(True) as db:
        opened = time.time()
        if db.execute('SELECT COUNT(*) FROM telegram_trials WHERE opened>?', (opened-60,)).fetchone()[0] >= 15:
            raise ValueError('Слишком много новых проверок. Повторите через минуту.')
        db.execute('INSERT INTO telegram_trials(token,profile_id,opened) VALUES(?,?,?)',
                   (token,profile_id,opened))
    return dict(token=token, url=f'https://t.me/{bot}?start=orbitcheck_{token}')


def telegram_trial_status(token):
    if not re.fullmatch(r'[A-Za-z0-9_-]{24}', str(token)):
        raise ValueError('Проверка не найдена')
    with database() as db:
        row = db.execute('SELECT profile_id,bound FROM telegram_trials WHERE token=? AND opened>?',
                         (token,time.time()-7200)).fetchone()
        if not row:
            raise ValueError('Проверка истекла. Откройте новую.')
        if not row[1]:
            return dict(bound=False)
        state = load(db,row[0])
        return dict(bound=True, plan=next(m['delivery'] for m in state['tele'] if m['kind']=='morning'),
                    protocol=next(m['delivery'] for m in state['tele'] if m['kind']=='approval'),
                    approval=state['draft']['status'], emails=len(state['outbox']),
                    tasks=sum(t['source']==state['draft']['title'] for t in state['tasks']),
                    meetings=sum(e['id']==state['draft']['id']+'-event' for e in state['events']))


def bind_telegram_trial(message_from_bot):
    chat = message_from_bot.get('chat', {})
    sender = message_from_bot.get('from', {}).get('id')
    text = message_from_bot.get('text') or ''
    match = re.fullmatch(r'/start orbitcheck_([A-Za-z0-9_-]{24})', text)
    if not match or chat.get('type')!='private' or sender is None or sender!=chat.get('id'):
        return False
    token = match.group(1)
    with database(True) as db:
        row = db.execute('SELECT profile_id FROM telegram_trials WHERE token=? AND bound=0 AND opened>?',
                         (token,time.time()-7200)).fetchone()
        if not row:
            return False
        day = date.fromisoformat('2026-12-08')
        state = new_profile(dict(name='Проверка жюри',role='Руководитель',telegram_chat=str(sender),example=True),day)
        morning(state, day)
        title = 'Контроль пилота · проверка жюри'
        notes = ('Решение: Согласовали проверку переноса задач в ORBIT.\n'
                 'Задача: Тестовый исполнитель | 2026-12-09 | Проверить создание поручения.\n'
                 'Встреча: 2026-12-10 11:00 | 30 | Проверить перенос встречи')
        state['meeting'] = dict(id=uuid.uuid4().hex[:12], title=title, started=now(), prior=[])
        draft_protocol(state,notes,title,'jury@orbit.example',parse_notes(notes))
        request_approval(state)
        save(db,row[0],state)
        db.execute('UPDATE telegram_trials SET bound=1 WHERE token=?',(token,))
    return True

def send_one():
    with database(True) as db:
        for pid, raw in db.execute('SELECT id,state FROM profiles').fetchall():
            state = json.loads(raw)
            pending = next((m for m in state['tele'] if m['delivery'] == 'queued'), None)
            if pending:
                pending['delivery'] = 'sending'
                save(db, pid, state)
                break
        else:
            return
    try:
        payload = dict(chat_id=pending['chat'], text=('ORBIT · ' + pending['title'] + '\n\n' + pending['body'])[:4000])
        if pending['kind'] == 'approval':
            buttons = [[dict(text='✓ Утвердить', callback_data=f'a:{pid}:{pending["ref"]}'),
                        dict(text='Вернуть', callback_data=f'r:{pid}:{pending["ref"]}')]]
            payload['reply_markup'] = dict(inline_keyboard=buttons)
        telegram('sendMessage', payload)
        status = 'sent'
    except Exception:
        status = 'failed'
    with database(True) as db:
        state = load(db, pid)
        for item in state['tele']:
            if item['id'] == pending['id']:
                item['delivery'] = status
        save(db, pid, state)


def reject(state, ref):
    draft = state['draft']
    if not draft or draft['id'] != ref or draft['status'] != 'pending':
        raise ValueError('Эта версия протокола уже обработана или устарела')
    draft.update(id=uuid.uuid4().hex[:12], status='draft')
    audit(state, 'Протокол возвращён на правку')


def callback(query):
    result = 'Доступ к этому утверждению ограничен'
    try:
        action, pid, ref = query['data'].split(':')
        chat = str(query['message']['chat']['id'])
        sender = str(query['from']['id'])
        with database(True) as db:
            state = load(db, pid)
            if pid.startswith('jury-') and not db.execute(
                    'SELECT 1 FROM telegram_trials WHERE profile_id=? AND opened>?', (pid,time.time()-7200)).fetchone():
                raise ValueError('Проверка истекла. Откройте новую.')
            if chat != sender or state['profile']['telegram_chat'] != sender:
                raise ValueError(result)
            if action == 'a':
                approve(state, ref, 'Telegram')
                result = 'Протокол утверждён'
            elif action == 'r':
                reject(state, ref)
                result = 'Протокол возвращён'
            save(db, pid, state)
    except (ValueError, KeyError) as exc:
        result = str(exc)
    telegram('answerCallbackQuery', dict(callback_query_id=query['id'], text=result[:190], show_alert=True))


def telegram_loop():
    offset = 0
    while True:
        try:
            updates = telegram('getUpdates', dict(offset=offset, timeout=3, allowed_updates=['message', 'callback_query']))
            for update in updates:
                offset = max(offset, update['update_id'] + 1)
                if query := update.get('callback_query'):
                    callback(query)
                if msg := update.get('message'):
                    if bind_telegram_trial(msg):
                        continue
                    if msg['chat']['type'] == 'private' and msg.get('text') in ('/start', '/id'):
                        telegram('sendMessage', dict(chat_id=msg['chat']['id'],
                                 text='ORBIT · ИИ-помощник. ID личного чата: ' + str(msg['chat']['id'])))
        except Exception:
            time.sleep(3)


def delivery_loop():
    while True:
        try:
            if SCHEDULE:
                with database(True) as db:
                    for pid, raw in db.execute("SELECT id,state FROM profiles WHERE id NOT LIKE 'jury-%'").fetchall():
                        state = json.loads(raw)
                        p = state['profile']
                        local = datetime.now(ZoneInfo(p['timezone']))
                        day, hm = local.date(), local.strftime('%H:%M')
                        key = day.isoformat()
                        if local.weekday() < 5 and p['morning'] <= hm < '12:00' and key not in state['schedule']:
                            morning(state, day)
                            reminders(state, day)
                            state['schedule'][key] = True
                            save(db, pid, state)
                        if local.weekday() == 4 and hm >= '17:00' and key+'-week' not in state['schedule']:
                            rows, _ = evaluate(state)
                            w = weekly(state, day, rows)
                            message(state, 'Итог недели', f"Расчётный резерв: {w['minutes']} мин. "
                                    f"Встречи: {w['meeting_minutes']} мин. Почта: {w['mail_minutes']} мин.", 'week')
                            state['schedule'][key+'-week'] = True
                            save(db, pid, state)
            if TELEGRAM_TOKEN:
                send_one()
        except Exception as exc:
            print('Background worker:', type(exc).__name__, flush=True)
        time.sleep(3)


def safe_ics(value):
    return value.replace('\\', '\\\\').replace('\r','').replace('\n','\\n').replace(';','\\;').replace(',','\\,')


def calendar_file(item):
    e = item['followup']
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    zone = ZoneInfo(item.get('timezone', 'Europe/Moscow'))
    def utc(k):
        return datetime.fromisoformat(e[k]).replace(tzinfo=zone).astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    return ('\r\n'.join(['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Orbit//RU','CALSCALE:GREGORIAN',
                         'BEGIN:VEVENT','UID:'+item['id']+'@orbit.local','DTSTAMP:'+stamp,
                         'DTSTART:'+utc('start'),'DTEND:'+utc('end'),
                         'SUMMARY:'+safe_ics(e['title']),'END:VEVENT','END:VCALENDAR',''])).encode()


class Handler(BaseHTTPRequestHandler):
    server_version = 'Orbit'
    def log_message(self, fmt, *args):
        if '/api/' not in str(args[0]):
            super().log_message(fmt, *args)

    def output(self, body, kind='application/json; charset=utf-8', code=200, filename=None):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        if filename:
            self.send_header('Content-Disposition', 'attachment; filename="' + filename + '"')
        self.end_headers()
        self.wfile.write(body)

    def valid_client(self):
        accepted = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if PUBLIC_HOST:
            accepted.add(PUBLIC_HOST)
        if self.headers.get('Host') not in accepted:
            self.output(dict(error='Неверный адрес сервера'), code=403)
            return False
        if DEMO_PASSWORD:
            expected = b'Basic ' + base64.b64encode(('orbit:' + DEMO_PASSWORD).encode())
            if not hmac.compare_digest(self.headers.get('Authorization','').encode(), expected):
                self.send_response(401)
                self.send_header('WWW-Authenticate', 'Basic realm="ORBIT"')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return False
        return True

    def do_GET(self):
        url = urlparse(self.path)
        query = {k:v[0] for k,v in parse_qs(url.query).items()}
        filename = {'/':'index.html', '/styles.css':'styles.css', '/ui.js':'ui.js',
                    '/avatar.js':'avatar.js', '/avatar.html':'avatar.html'}.get(url.path)
        try:
            if not self.valid_client():
                return
            if filename:
                kind = mimetypes.guess_type(filename)[0] + '; charset=utf-8'
                self.output((WEB / filename).read_bytes(), kind)
                return
            if url.path == '/api/avatar-audio':
                self.output(dict(available=microphone_available(), ready=microphone_ready()))
                return
            if url.path == '/api/readiness':
                result = dict(model=False, bot=False, username=None)
                if MODEL_URL and MODEL:
                    headers = {'Authorization': 'Bearer ' + MODEL_KEY} if MODEL_KEY else {}
                    try:
                        with urlopen(Request(MODEL_URL+'/models', headers=headers), timeout=4) as response:
                            result['model'] = any(row.get('id') == MODEL for row in json.load(response)['data'])
                    except (OSError, ValueError, KeyError):
                        pass
                if TELEGRAM_TOKEN:
                    try:
                        result.update(bot=True, username=telegram('getMe', timeout=4).get('username'))
                    except (OSError, ValueError, RuntimeError):
                        pass
                self.output(result)
                return
            if url.path == '/api/voice':
                phrase = query.get('text', '')
                if not 0 < len(phrase) <= 1000:
                    raise ValueError('Реплика должна содержать от 1 до 1000 символов')
                try:
                    self.output(speech(phrase), 'audio/wav')
                except (RuntimeError, OSError) as exc:
                    raise ValueError('Локальный голос недоступен') from exc
                return
            with database() as db:
                if url.path == '/api/state':
                    self.output(view(db, query.get('profile','ivan'), date.fromisoformat(query.get('day', DEMO_DAY))))
                    return
                if url.path in ('/api/eml', '/api/ics'):
                    state = load(db, normal_profile_id(query.get('profile','ivan')))
                    item = next((item for item in state['outbox'] if item['id'] == query.get('id')), None)
                    if not item:
                        raise ValueError('Отправление не найдено')
                    if url.path.endswith('/ics') and item['followup']:
                        self.output(calendar_file(item), 'text/calendar; charset=utf-8', filename='orbit.ics')
                        return
                    if url.path.endswith('/eml'):
                        email = EmailMessage(policy=SMTP)
                        email['Subject'] = item['title'].replace('\r',' ').replace('\n',' ')
                        email['To'] = ', '.join(item['recipients'])
                        email['Date'] = formatdate(usegmt=True)
                        email['X-Unsent'] = '1'
                        email.set_content(item['body'])
                        if item['followup']:
                            email.add_attachment(calendar_file(item), maintype='text', subtype='calendar', filename='orbit.ics')
                        self.output(email.as_bytes(), 'message/rfc822', filename='orbit.eml')
                        return
            self.output(dict(error='Страница не найдена'), code=404)
        except ValueError as exc:
            self.output(dict(error=str(exc)), code=400)

    def do_POST(self):
        try:
            origin = self.headers.get('Origin')
            host = self.headers.get('Host')
            if not self.valid_client():
                return
            if origin and urlparse(origin).netloc != host:
                self.output(dict(error='Источник запроса не совпадает'), code=403)
                return
            if urlparse(self.path).path == '/api/transcribe':
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= audio_notes.MAX_UPLOAD:
                    raise ValueError('Выберите запись до 24 МиБ')
                if self.headers.get_content_type() != 'application/octet-stream':
                    raise ValueError('Ожидается аудиофайл')
                start = time.monotonic()
                result = audio_notes.transcribe(self.rfile.read(length))
                result['elapsed'] = round(time.monotonic() - start, 2)
                self.output(result)
                return
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('Требуется JSON-запрос')
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 140000:
                raise ValueError('Запрос слишком велик или пуст')
            request = json.loads(self.rfile.read(length))
            action = urlparse(self.path).path.removeprefix('/api/')
            pid = normal_profile_id(request.get('profile', 'ivan'))
            day = date.fromisoformat(request.get('day', DEMO_DAY))
            payload = request.get('payload') or {}
            if action == 'telegram-trial':
                self.output(create_telegram_trial())
                return
            if action == 'telegram-trial-status':
                self.output(telegram_trial_status(payload.get('token')))
                return
            if REVIEW_TELEGRAM and action in ('profile-create','profile-save'):
                payload = dict(payload,telegram_chat='')
            if action == 'avatar-audio':
                if payload.get('enabled') is True:
                    start_microphone()
                else:
                    stop_microphone()
                self.output(dict(available=microphone_available(), ready=microphone_ready()))
                return
            if action == 'avatar-relay':
                phrase = str(payload.get('text','')).strip()
                if not 0 < len(phrase) <= 1000:
                    raise ValueError('Реплика должна содержать от 1 до 1000 символов')
                try:
                    wav = speech(phrase)
                    relay_to_microphone(wav)
                except (OSError, RuntimeError) as exc:
                    raise ValueError('Голос недоступен для передачи в микрофон') from exc
                self.output(wav, 'audio/wav')
                return
            if action == 'mail-preview':
                draft_mail = {key: str(payload.get(key, '')).strip()[:limit] for key, limit in
                              (('subject', 250), ('body', 6000), ('sender_role', 100), ('to', 800))}
                if not draft_mail['subject'] or not draft_mail['body']:
                    raise ValueError('Введите тему и текст письма')
                with database() as db:
                    state = load(db, pid)
                self.output(dict(route=route_mail(draft_mail, state['profile'], state['people'], blind=True)))
                return
            if action == 'draft':
                raw_notes = str(payload.get('notes','')).strip()[:100000]
                with database() as db:
                    pre = load(db, pid)
                    if not pre['meeting'] or pre['meeting']['id'] != payload.get('meetingId'):
                        raise ValueError('Сначала начните встречу')
                t0 = time.monotonic()
                extracted = extract(raw_notes, MODEL_URL, MODEL, MODEL_KEY)
                elapsed = time.monotonic() - t0
            with database(True) as db:
                state = load(db, pid)
                detail = ''
                if action == 'profile-create':
                    pid = uuid.uuid4().hex[:10]
                    state = new_profile(payload, day)
                    detail = 'Новый профиль подключён'
                elif action == 'profile-save':
                    state['profile'] = sanitized_profile(payload, state['profile'])
                    audit(state, 'Настройки профиля обновлены')
                    detail = 'Профиль сохранён'
                elif action == 'profile-import':
                    stats = import_records(state, payload)
                    keys = dict(inbox='писем', events='событий', tasks='задач', people='контактов')
                    detail = 'Импорт: ' + ', '.join(str(count) + ' ' + keys[k] for k, count in stats.items())
                    audit(state, 'Импорт данных профиля', detail)
                elif action == 'morning':
                    morning(state, day)
                    detail = 'План подготовлен для Telegram'
                elif action == 'batch':
                    detail = f'Обработано писем по правилам: {batch_mail(state)}'
                elif action == 'decision':
                    ids = set(payload.get('ids', []))
                    rows, _ = evaluate(state)
                    if not ids or not ids.issubset({r['id'] for r in rows if
                                                    r['action']=='спросить_руководителя' and not r['decision']}):
                        raise ValueError('Письмо уже обработано или отсутствует')
                    decision = 'Одобрено руководителем' if payload.get('accept') is True else 'Отклонено руководителем'
                    state['decisions'].update({i:decision for i in ids})
                    audit(state, decision, f'Писем: {len(ids)}')
                    detail = decision
                elif action == 'protect':
                    monday = day - timedelta(days=day.weekday())
                    added = protect(state['events'], monday, state['profile']['protected_minutes'])
                    detail = f'Добавлено защищённых блоков: {len(added)}'
                    audit(state, 'Время стратегии защищено', detail)
                elif action == 'reminders':
                    detail = f'Задач в новом напоминании: {reminders(state, day)}'
                elif action == 'task-done':
                    task = next((t for t in state['tasks'] if t['id'] == payload.get('id')), None)
                    if not task:
                        raise ValueError('Задача не найдена')
                    task['status'] = 'готово'
                    detail = 'Задача закрыта'
                elif action == 'meeting-start':
                    if state['draft'] and state['draft']['status'] == 'pending':
                        raise ValueError('Сначала обработайте протокол на утверждении')
                    title = str(payload.get('title','')).strip()[:140]
                    if not title:
                        raise ValueError('Укажите название встречи')
                    previous = state['draft'] if state['draft'] and state['draft']['status'] == 'approved' else None
                    prior = [dict(source='Предыдущий утверждённый протокол', question='Какой статус? '+t['task'])
                             for t in previous['tasks'][:3]] if previous and previous['tasks'] else []
                    if not prior:
                        prior = [dict(source='Открытые вопросы из профиля', question=q)
                                 for q in state['profile'].get('prior', '').splitlines() if q.strip()][:8]
                    if not prior and pid == 'ivan':
                        prior = DEMO_PRIOR
                    state['meeting'] = dict(id=uuid.uuid4().hex[:12], title=title, started=now(), prior=prior)
                    state['draft'] = None
                    audit(state, 'Встреча начата', title)
                    detail = 'Встреча начата'
                elif action == 'meeting-end':
                    if state['meeting'] and not state['meeting'].get('ended_at'):
                        state['meeting']['ended_at'] = now()
                        audit(state, 'Встреча завершена')
                    detail = 'Время окончания встречи зафиксировано'
                elif action == 'draft':
                    if not state['meeting'] or state['meeting']['id'] != payload.get('meetingId'):
                        raise ValueError('Встреча сменилась. Заново откройте форму протокола.')
                    draft = draft_protocol(state, raw_notes, state['meeting']['title'],
                                           str(payload.get('recipients','')), extracted)
                    draft['generation_ms'] = round(elapsed*1000,2)
                    detail = 'Черновик протокола сформирован'
                elif action == 'request-approval':
                    request_approval(state)
                    detail = 'Протокол отправлен на утверждение'
                elif action == 'resend':
                    item = next((m for m in state['tele'] if m['id'] == payload.get('id')), None)
                    if not item or item['delivery'] != 'failed' or not TELEGRAM_TOKEN or not state['profile']['telegram_chat']:
                        raise ValueError('Сообщение нельзя переотправить')
                    if item['kind'] == 'approval' and (not state['draft'] or state['draft']['id'] != item['ref']
                                                       or state['draft']['status'] != 'pending'):
                        raise ValueError('Версия протокола уже устарела')
                    item.update(delivery='queued', chat=state['profile']['telegram_chat'])
                    detail = 'Сообщение снова в очереди Telegram'
                elif action == 'approve':
                    if TELEGRAM_TOKEN and state['profile']['telegram_chat']:
                        raise ValueError('Подтвердите протокол в Telegram')
                    approve(state, payload.get('id'), 'демо Telegram')
                    detail = 'Утверждено. Outlook, задачи и календарь обновлены'
                elif action == 'reject':
                    if TELEGRAM_TOKEN and state['profile']['telegram_chat']:
                        raise ValueError('Верните протокол на правку в Telegram')
                    reject(state, payload.get('id'))
                    detail = 'Черновик возвращён'
                elif action == 'correct-task':
                    correct_task(state, payload)
                    detail = 'Поручение исправлено. Подтвердите новую версию.'
                elif action == 'memory':
                    rule = payload.get('rule')
                    titles = dict(owners_first='Поручения сначала · ответственный → действие → срок',
                                  focus_first='Добавлять фокус руководителя в начале протокола')
                    edit_rule(state, rule, titles.get(rule, ''))
                    detail = 'Правка запомнена в этом профиле'
                else:
                    self.output(dict(error='Операция не найдена'), code=404)
                    return
                save(db, pid, state)
                result = view(db, pid, day)
            self.output(dict(state=result, detail=detail))
        except (ValueError, TypeError, KeyError) as exc:
            self.output(dict(error=str(exc)), code=400)
        except Exception as exc:
            print(type(exc).__name__, str(exc), flush=True)
            self.output(dict(error='Внутренняя ошибка сервера'), code=500)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='ORBIT · локальное демо')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--bind', default='127.0.0.1')
    args = parser.parse_args()
    if args.bind != '127.0.0.1' and (not PUBLIC_HOST or not DEMO_PASSWORD):
        parser.error('Для внешнего стенда нужны ORBIT_PUBLIC_HOST и ORBIT_DEMO_PASSWORD')
    setup()
    if TELEGRAM_TOKEN:
        threading.Thread(target=telegram_loop, daemon=True).start()
    if TELEGRAM_TOKEN or SCHEDULE:
        threading.Thread(target=delivery_loop, daemon=True).start()
    print(f'ORBIT → http://127.0.0.1:{args.port}', flush=True)
    ThreadingHTTPServer((args.bind, args.port), Handler).serve_forever()
