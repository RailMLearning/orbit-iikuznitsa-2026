"""Dataset parsing and profile-independent policy."""
import csv
import re
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / 'materials' / 'dataset'
DEMO_DAY = '2026-12-07'
CRITICAL = {'деньги', 'кадры', 'обязательства_клиентам', 'руководство'}
ACTION_LABELS = {
    'спросить_руководителя': 'Решение руководителя',
    'делегировать': 'Делегировать',
    'авто': 'Обработать по правилу',
    'в_сводку': 'В сводку',
    'игнорировать': 'Пропустить',
}
RULES = {'calendar': 'авто', 'reports': 'в_сводку', 'newsletters': 'игнорировать',
         'sales': 'делегировать', 'service': 'делегировать', 'access': 'делегировать'}
DEMO_TRANSCRIPT = '''Решение: Начинаем с пилота Store → 1С → CRM на тестовых заказах.
Задача: Алексей Новиков | 2026-12-09 | Проверить дубли на 20 тестовых заказах и приложить выборку.
Задача: Анна Волкова | 2026-12-10 | Подготовить список сценариев обработки веб-заявок.
Открытый вопрос: Команда 1С пока не подтвердила доступность ресурсов.
Встреча: 2026-12-11 11:00 | 30 | Контроль пилота CRM'''
DEMO_PRIOR = [
    {'source': 'Дальнейшие шаги · п. 1', 'question': 'Готова ли концепция интеграции CRM и Store? Какие сценарии включаем в пилот?'},
    {'source': 'Дальнейшие шаги · п. 3', 'question': 'Кто со стороны 1С подтвердит ресурсы и возьмёт следующий шаг?'},
    {'source': 'Обсуждение · п. 1', 'question': 'Как проверяем дубли и кто подготовит тестовую выборку?'},
]
SENSITIVE_RULES = (
    ('деньги', r'скидк|рассрочк|предоплат|отсрочк.{0,20}(платеж|оплат)|перераспредел|'
               r'согласу[йеи].{0,35}(бюджет|оплат|цену|тариф)|одобри.{0,25}(расход|оплат|бюджет)|'
               r'(бюджет|смет[ау]).{0,30}(утверд|одобр)|бюджетн.{0,15}лимит|'
               r'утвердите закупку|выстав.{0,16}счет|измен.{0,12}услов.{0,12}оплат'),
    ('кадры', r'оффер|увольн|принять на работу|найм|отпуск|компенсаци.{0,15}сотрудник|'
              r'кандидат.{0,35}(позиц|ваканс|сотрудник)|сокращ.{0,15}(штат|персонал)'),
    ('обязательства_клиентам', r'гарантир|обязуемся|подтвердите.{0,25}(срок|поставку|отгрузку|запуск)|'
                               r'обеща.{0,25}(до |к |клиент)|'
                               r'(срок|дат[ау]).{0,30}(поставк|запуск|отгрузк|внедрен)|'
                               r'(подтверд|соглас|зафиксир).{0,60}(запуск будет|поставим|поставку|отгруз|'
                               r'получим.{0,20}решение|обязательств)'),
    ('руководство', r'совет[ау]? директор|генеральн.{0,18}директор|коммерческ.{0,18}директор')
)
ROUTING_RULES = (
    ('приглашение', r'приглашаем выступить|приглашение спикером|выступить на (конференц|форум)'),
    ('доступы', r'доступ.{0,16}(к |в )?(CRM|портал|систем|учет)|права доступа|учетн.{0,8}запис'),
    ('клиенты', r'жалоб|недоволен|инцидент.{0,12}клиент|эскалаци.{0,14}(служб|поддерж)'),
    ('продажи', r'коммерческ.{0,6}предложени|\bпросим кп\b|\bзапрос кп\b|\bпришлите кп\b'),
    ('календарь', r'(перенос|сдвинуть|перенес|подтверд|переплан).{0,35}(встреч|планер|статус)|'
                  r'(встреч|планер).{0,52}(перенес|подтверд|перенос)'),
    ('отчёт', r'дашборд|прогноз|\bотчет\b|еженедельн.{0,12}сводк'),
    ('статус', r'^статус\b|еженедельный статус|апдейт по'),
)
CRITICAL_EXPLANATIONS = {
    'деньги': 'Финансовые условия требуют подтверждения руководителя',
    'кадры': 'Кадровое решение требует подтверждения руководителя',
    'обязательства_клиентам': 'Обязательство перед клиентом требует подтверждения руководителя',
    'руководство': 'Коммуникация с руководством требует личного решения',
}


def identify(mail, people=(), blind=False):
    subject = (mail.get('subject') or '').lower().replace('ё','е')
    text = subject + ' ' + (mail.get('body') or '').lower().replace('ё','е')
    role = mail.get('sender_role') or ''
    supplied = '' if blind else mail.get('category', '')
    addresses = set(re.findall(r'[\w.+-]+@[\w.-]+', str(mail.get('to') or '').lower()))
    management = {(p.get('email') or f"{p['id']}@company.example").lower() for p in people
                  if p.get('role_for_leader') == 'руководитель руководителя'}
    if role == 'руководитель руководителя' or addresses & management:
        return 'руководство', 'отправитель или получатель из руководства'
    if supplied in CRITICAL:
        return supplied, 'критическая категория из метаданных'
    for category, pattern in SENSITIVE_RULES:
        hit = re.search(pattern, text, re.I)
        if hit:
            return category, 'сигнал в тексте · «' + hit.group(0)[:100] + '»'
    for category, pattern in ROUTING_RULES:
        hit = re.search(pattern, text, re.I)
        if hit:
            return category, 'сигнал в тексте · «' + hit.group(0)[:100] + '»'
    if role == 'приглашение':
        return role, 'роль отправителя'
    if role == 'рассылка':
        return role, 'тип отправителя'
    return (supplied, 'категория из метаданных') if supplied else ('неясно', 'надёжного маршрута нет')


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def parse_calendar(raw):
    events = []
    for block in raw.split('BEGIN:VEVENT')[1:]:
        fields = {}
        for line in block.splitlines():
            key, sep, value = line.partition(':')
            if sep and key in {'UID', 'DTSTART', 'DTEND', 'SUMMARY', 'CATEGORIES'}:
                fields[key] = value
        start = datetime.strptime(fields['DTSTART'], '%Y%m%dT%H%M%S')
        end = datetime.strptime(fields['DTEND'], '%Y%m%dT%H%M%S')
        events.append(dict(id=fields['UID'], start=start.isoformat(timespec='minutes'),
                           end=end.isoformat(timespec='minutes'), title=fields['SUMMARY'],
                           category=fields['CATEGORIES']))
    return sorted(events, key=lambda event: event['start'])


def seed():
    profile = dict(name='Иван Петров', role='Руководитель SMB и Digital',
                   goals='Выполнить план продаж SMB\nЗапустить канал «Облако Плюс»\nСократить время ответа сервиса до 4 часов',
                   tone='Коротко, по делу, с конкретным следующим шагом и сроком.',
                   telegram_chat='', timezone='Europe/Moscow', morning='08:30',
                   rules=RULES.copy(),
                   owners={'sales': 'Ольга Смирнова', 'service': 'Мария Лебедева',
                           'access': 'Екатерина Соколова'},
                   mail_minutes=4, protected_minutes=90)
    has_dataset = all((DATASET / f).is_file() for f in ('inbox.csv','calendar.ics','tasks.csv','org_structure.csv'))
    if has_dataset:
        inbox = read_csv(DATASET / 'inbox.csv')
        events = parse_calendar((DATASET / 'calendar.ics').read_text())
        tasks = read_csv(DATASET / 'tasks.csv')
        people = read_csv(DATASET / 'org_structure.csv')
    else:
        inbox, events, tasks, people = public_example()
    return dict(profile=profile, inbox=inbox, events=events, tasks=tasks, people=people,
                dataset='track' if has_dataset else 'example',
                memory=[], draft=None, tele=[], outbox=[], audit=[], mail_results={},
                reminders={}, decisions={}, schedule={}, meeting=None)


def public_example():
    examples = (
        ('Перенос статуса канала', 'Давайте перенесём встречу на среду в 15:00.', 'подчинённый', 'авто'),
        ('Пилот Пульс', 'Можете подтвердить срок запуска для клиента?', 'клиент', 'спросить_руководителя'),
        ('Запрос клиента', 'Пришлите КП на 25 рабочих мест.', 'клиент', 'делегировать'),
        ('Недельный прогноз', 'Прогноз на месяц: 105% от плана.', 'подчинённый', 'в_сводку'),
        ('План обновлений', 'Новый вебинар по работе с продуктом.', 'рассылка', 'игнорировать'),
        ('Запрос на лимит', 'Нужно утвердить бюджет на исследование.', 'коллега', 'спросить_руководителя'),
    )
    inbox = [dict(id=f'ex-{i}', subject=topic, body=body, sender_role=role,
                  from_name=role.capitalize(), from_email=f'mail-{i}@demo.example',
                  received=f'2026-12-08 08:{10+i}', expected_action=expected)
             for i, (topic, body, role, expected) in enumerate(examples)]
    events = [dict(id='ex-e1', title='Планёрка направления', category='операционная',
                   start='2026-12-08T10:00', end='2026-12-08T10:30'),
              dict(id='ex-e2', title='1:1 с Ольгой Смирновой', category='один_на_один',
                   start='2026-12-08T11:00', end='2026-12-08T11:30')]
    tasks = [dict(id='ex-t1', owner='Ольга Смирнова', due='2026-12-08',
                  task='Подготовить обзор воронки пилота', status='в работе', source='Демо')]
    return inbox, events, tasks, []


def classify(mail, profile):
    category = mail['category']
    role = mail.get('sender_role')
    if category in CRITICAL:
        return 'спросить_руководителя', CRITICAL_EXPLANATIONS[category], ''
    if category == 'приглашение':
        return 'спросить_руководителя', 'Внешнее выступление требует согласия', ''
    rule = {'продажи': 'sales', 'клиенты': 'service', 'доступы': 'access', 'отчёт': 'reports',
            'статус': 'reports', 'календарь': 'calendar', 'рассылка': 'newsletters'}.get(category)
    action = profile['rules'].get(rule, 'спросить_руководителя')
    if action == 'авто' and role != 'подчинённый':
        return 'спросить_руководителя', 'Автоматические действия только для внутренних встреч', ''
    owner = profile['owners'].get(rule, '') if action == 'делегировать' else ''
    if action == 'делегировать' and not owner:
        return 'спросить_руководителя', 'Нет ответственного в профиле', ''
    reasons = {'авто': 'Внутренняя встреча · проверяется календарь',
               'делегировать': 'Маршрут из профиля руководителя',
               'в_сводку': 'Информационное письмо для плана',
               'игнорировать': 'Рассылка вне приоритетов',
               'спросить_руководителя': 'Требуется решение по настройкам профиля'}
    if rule == 'access' and action == 'делегировать':
        return action, 'Передать после кадрового решения · доступ выдаёт ответственный', owner
    return action, reasons[action], owner


def route_mail(mail, profile, people=(), blind=False):
    category, signal = identify(mail, people, blind)
    action, why, owner = classify(dict(mail, category=category), profile)
    return dict(category=category, routeSignal=signal, action=action, why=why, delegate=owner)


def evaluate(state):
    rows = []
    for raw in state['inbox']:
        analysis = route_mail(raw, state['profile'], state['people'])
        public = {k: v for k, v in raw.items() if k not in {'expected_action', 'reason'}}
        public.update(analysis)
        rows.append(dict(public,
                         result=state['mail_results'].get(raw['id']),
                         decision=state['decisions'].get(raw['id'])))
    pairs = [(raw, row) for raw, row in zip(state['inbox'], rows) if raw.get('expected_action')]
    outside = sum(r['action'] != 'спросить_руководителя' for r in rows)
    bypass = sum(r['action'] != 'спросить_руководителя' and r['category'] in CRITICAL for r in rows)
    themes = len({(raw['subject'],raw['body'],raw.get('sender_role')) for raw, _ in pairs})
    blind_matched = sum(route_mail(raw,state['profile'],state['people'],blind=True)['action'] ==
                        raw['expected_action'] for raw, _ in pairs)
    return rows, dict(total=len(rows), outside=outside, decisions=len(rows)-outside, blind_matched=blind_matched, themes=themes,
                      matched=sum(r['action'] == raw['expected_action'] for raw, r in pairs),
                      labeled=len(pairs), bypass=bypass)


def equivalent_meeting(event):
    return event['category'] == 'операционная' and re.match(
        r'Планёрка|Статус |Синк с ИТ|Маркетинг:|Клиентский сервис:|Партнёрский канал:|Подведение итогов',
        event['title']) is not None


def weekly(state, day, rows):
    monday = day - timedelta(days=day.weekday())
    end = (monday + timedelta(days=7)).isoformat()
    start = monday.isoformat()
    candidates = [e for e in state['events'] if start <= e['start'][:10] < end and equivalent_meeting(e)]
    # Merge overlaps to avoid counting the same minutes twice.
    spans = []
    for event in sorted(candidates, key=lambda e: e['start']):
        a, b = [datetime.fromisoformat(event[k]) for k in ('start', 'end')]
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    meeting_minutes = sum(int((b-a).total_seconds()/60) for a, b in spans)
    outside = sum(start <= r['received'][:10] < end and r['action'] != 'спросить_руководителя' for r in rows)
    mail_minutes = outside * state['profile']['mail_minutes']
    return dict(start=start, meetings=len(candidates), meeting_minutes=meeting_minutes,
                mail_count=outside, mail_minutes=mail_minutes, minutes=meeting_minutes+mail_minutes)


def conflict(events, a, b, ignored=None):
    return next((e for e in events if e['id'] != ignored and e['start'] < b and e['end'] > a), None)


def protect(events, day, duration, days=5):
    added = []
    for n in range(days):
        d = (day + timedelta(days=n)).isoformat()
        if date.fromisoformat(d).weekday() >= 5:
            continue
        if any(e['start'][:10] == d and e['category'] == 'стратегия' for e in events):
            continue
        start = datetime.fromisoformat(d + 'T09:00')
        limit = datetime.fromisoformat(d + 'T18:00')
        while start + timedelta(minutes=duration) <= limit:
            end = start + timedelta(minutes=duration)
            a, b = [t.isoformat(timespec='minutes') for t in (start, end)]
            if not conflict(events, a, b):
                event = dict(id='strategy-' + d, start=a, end=b, title='Стратегия · защищённое время', category='стратегия')
                events.append(event)
                added.append(event)
                break
            start += timedelta(minutes=15)
    return added


def parse_notes(raw):
    draft = dict(summary=[], tasks=[], questions=[], followup=None)
    for line in raw.splitlines():
        label, sep, body = line.strip().partition(':')
        if not sep or not body.strip():
            continue
        body = body.strip()
        label = label.lower()
        if label == 'решение':
            draft['summary'].append(body)
        elif label in ('открытый вопрос', 'вопрос'):
            draft['questions'].append(body)
        elif label == 'задача':
            parts = [part.strip() for part in body.split('|', 2)]
            if len(parts) != 3 or not parts[0] or not parts[2]:
                raise ValueError('Формат задачи: ответственный | ГГГГ-ММ-ДД | действие')
            date.fromisoformat(parts[1])
            draft['tasks'].append(dict(owner=parts[0], due=parts[1], task=parts[2]))
        elif label == 'встреча':
            parts = [part.strip() for part in body.split('|', 2)]
            if len(parts) != 3 or not parts[2]:
                raise ValueError('Формат встречи: ГГГГ-ММ-ДД ЧЧ:ММ | минуты | название')
            a = datetime.strptime(parts[0], '%Y-%m-%d %H:%M')
            minutes = int(parts[1])
            if not 5 <= minutes <= 180:
                raise ValueError('Встреча должна длиться от 5 до 180 минут')
            draft['followup'] = dict(title=parts[2], start=a.isoformat(timespec='minutes'),
                                     end=(a+timedelta(minutes=minutes)).isoformat(timespec='minutes'),
                                     category='операционная')
    if not any([draft['summary'], draft['tasks'], draft['questions'], draft['followup']]):
        raise ValueError('Добавьте строки «Решение:», «Задача:» или «Вопрос:»')
    return draft


def render_protocol(draft, profile, memory):
    sections = [
        ('Решения', draft['summary']),
        ('Поручения', [f"{t['task']} · {t['owner']} · до {t['due']}" for t in draft['tasks']]),
        ('Открытые вопросы', draft['questions']),
    ]
    if any(m['rule'] == 'owners_first' for m in memory):
        sections[0], sections[1] = sections[1], sections[0]
        sections[0] = ('Поручения', [f"{t['owner']} → {t['task']} · до {t['due']}" for t in draft['tasks']])
    lines = [draft['title'], 'ИИ-помощник · ' + profile['name']]
    for heading, content in sections:
        if content:
            lines += ['', heading, *('• ' + value for value in content)]
    if draft['followup']:
        f = draft['followup']
        lines += ['', 'Следующая встреча', f"{f['start'].replace('T', ' ')} · {f['title']}"]
    if any(m['rule'] == 'focus_first' for m in memory) and profile['goals'].strip():
        lines[2:2] = ['', 'Фокус руководителя', profile['goals'].splitlines()[0]]
    return '\n'.join(lines)


def import_records(state, files):
    """Append validated profile-owned data. IDs already in use are preserved."""
    definitions = {
        'inbox': ({'id','received','from_name','from_email','sender_role','subject','body'},
                  {'category','expected_action','reason','to'}),
        'tasks': ({'id','task','owner','due','status','source'}, set()),
        'people': ({'id','name','position','role_for_leader','reports_to'}, {'email'}),
    }
    added = {}
    for key, raw in files.items():
        if not raw or key not in {*definitions, 'events'}:
            continue
        if not isinstance(raw, str):
            raise ValueError('Файл должен быть текстовым')
        if key == 'events':
            try:
                incoming = parse_calendar(raw)
            except (KeyError, ValueError) as exc:
                raise ValueError('ICS должен содержать DTSTART, DTEND, SUMMARY, CATEGORIES и UID') from exc
            if not incoming or any(e['start'] >= e['end'] for e in incoming):
                raise ValueError('Календарь пуст или содержит некорректные интервалы')
        else:
            required, optional = definitions[key]
            reader = csv.DictReader(raw.lstrip('\ufeff').splitlines(keepends=True))
            if not required.issubset(set(reader.fieldnames or [])):
                missing = ', '.join(sorted(required - set(reader.fieldnames or [])))
                raise ValueError('В CSV отсутствуют столбцы: ' + missing)
            incoming = []
            for row in reader:
                if None in row or any(row.get(field) is None for field in required):
                    raise ValueError('Не удалось прочитать строку CSV')
                item = {k:v.strip() for k,v in row.items() if k in required | optional and v is not None}
                if any(not item[field] for field in required-{'source','reports_to'}):
                    raise ValueError('Обязательные значения CSV не заполнены')
                if key == 'inbox':
                    stamp = datetime.fromisoformat(item['received'])
                    if stamp.tzinfo or len(item['received']) < 16:
                        raise ValueError('Письмам нужна локальная дата и время без часового пояса')
                    item['received'] = stamp.isoformat(sep=' ', timespec='minutes')
                elif key == 'tasks':
                    item['due'] = date.fromisoformat(item['due']).isoformat()
                incoming.append(item)
        have = {row['id'] for row in state[key]}
        added[key] = 0
        for item in incoming:
            if item['id'] in have:
                continue
            have.add(item['id'])
            state[key].append(item)
            added[key] += 1
    if not added:
        raise ValueError('Выберите хотя бы один файл CSV или ICS')
    return added
