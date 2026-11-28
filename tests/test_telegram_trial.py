import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import app


class TelegramTrialTest(unittest.TestCase):
    def test_separate_approval_for_each_reviewer(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(app,'DB',Path(directory)/'review.sqlite'), \
             patch.object(app,'TELEGRAM_TOKEN','test'), \
             patch.object(app,'telegram',return_value={'username':'test_jury_bot'}):
            app.setup()
            first, second = app.create_telegram_trial(), app.create_telegram_trial()
            for trial, chat in ((first,10000001),(second,10000002)):
                message={'chat':{'type':'private','id':chat}, 'from':{'id':chat},
                         'text':'/start orbitcheck_'+trial['token']}
                self.assertTrue(app.bind_telegram_trial(message))
                self.assertFalse(app.bind_telegram_trial(message))
            with app.database() as db:
                pid=db.execute('SELECT profile_id FROM telegram_trials WHERE token=?',(first['token'],)).fetchone()[0]
                draft_id=app.load(db,pid)['draft']['id']
                ordinary=app.view(db,'ivan',date.fromisoformat(app.DEMO_DAY))
                self.assertEqual([p['id'] for p in ordinary['profiles']],['ivan'])
                with self.assertRaises(ValueError):
                    app.view(db,pid,date.fromisoformat(app.DEMO_DAY))

            def approve_from(chat):
                app.callback({'data':f'a:{pid}:{draft_id}','id':'query',
                              'from':{'id':chat},'message':{'chat':{'id':chat}}})

            approve_from(10000002)
            self.assertEqual(app.telegram_trial_status(first['token'])['approval'],'pending')
            approve_from(10000001)
            status=app.telegram_trial_status(first['token'])
            self.assertEqual(status['approval'],'approved')
            self.assertEqual((status['tasks'], status['meetings'], status['emails']),(1,1,1))
            self.assertEqual(app.telegram_trial_status(second['token'])['approval'],'pending')
