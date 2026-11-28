import unittest
from unittest.mock import patch

from app import approve, correct_task, draft_protocol, request_approval
from domain import DEMO_TRANSCRIPT, evaluate, parse_notes, route_mail, seed
from transcript import validated


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.state = seed()

    def test_metadata_cannot_relax_financial_gate(self):
        mail = dict(subject='Сводка по итогам', body='Дадим клиенту отсрочку по оплате',
                    category='отчёт', sender_role='подчинённый')
        route = route_mail(mail, self.state['profile'], self.state['people'])
        self.assertEqual(route['category'], 'деньги')
        self.assertEqual(route['action'], 'спросить_руководителя')

    def test_processed_dataset_can_be_evaluated_without_categories(self):
        _, metrics = evaluate(self.state)
        if self.state['dataset'] == 'track':
            self.assertEqual((metrics['matched'], metrics['blind_matched'], metrics['labeled']), (80, 80, 80))
            self.assertEqual(metrics['themes'], 17)
        else:
            self.assertEqual(metrics['blind_matched'], metrics['labeled'])
        self.assertEqual(metrics['bypass'], 0)

    def test_task_requires_exact_owner_and_due_in_evidence(self):
        extracted = dict(kind='task',text='Проверить дубли',line=1,owner='Алексей Новиков',due='2026-12-09')
        lines = {1:'Алексей Новиков: Я проверю дубли на этой неделе.'}
        result = list(validated([extracted], lines))
        self.assertEqual(result[0][0], 'question')
        self.assertEqual(result[0][2]['quote'], lines[1])

    def test_old_approval_and_duplicate_do_not_execute(self):
        state = self.state
        state['meeting'] = {'id':'test'}
        draft = draft_protocol(state, DEMO_TRANSCRIPT, 'CRM', 'lead@example.com', parse_notes(DEMO_TRANSCRIPT))
        original = draft['id']
        with patch('app.TELEGRAM_TOKEN',''):
            request_approval(state)
            correct_task(state, dict(id=original,index=0,owner='Мария Лебедева',due='2026-12-09',phrase='дубли на 20'))
            new = draft['id']
            self.assertNotEqual(new, original)
            with self.assertRaises(ValueError):
                approve(state,original,'test')
            self.assertEqual(state['outbox'],[])
            request_approval(state)
            tasks_before = len(state['tasks'])
            approve(state,new,'test')
            with self.assertRaises(ValueError):
                approve(state,new,'test')
        self.assertEqual(len(state['outbox']),1)
        self.assertEqual(len(state['tasks']),tasks_before+2)
        self.assertEqual(state['tasks'][-2]['owner'],'Мария Лебедева')


if __name__ == '__main__':
    unittest.main()
