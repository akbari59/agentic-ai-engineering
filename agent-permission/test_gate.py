import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from gate import setup, propose, review, change, dispatch, write


class TestGate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'test.db'
        setup(self.path)
        self.job = (self.path,'meeting','Alex')
        propose(*self.job, {'guest':'Priya'})
        self.v, self.draft = review(*self.job)

    def approve(self):
        self.assertTrue(change(*self.job,self.v,'approve',until=100))

    def send(self,now=90):
        return dispatch(self.path,'meeting',self.v,lambda:now)

    def test_concurrent(self):
        self.approve()
        barrier = Barrier(2)
        def worker(_):
            barrier.wait(timeout=5)
            return self.send()
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(worker,range(2)),['queued','held'])
        with write(self.path) as db:
            self.assertEqual(db.execute('SELECT * FROM outbox').fetchall(),
                             [('meeting',1,'{"guest": "Priya"}')])

    def test_expiry(self):
        self.approve()
        self.assertEqual(self.send(100),'held')

    def test_revoke(self):
        self.approve()
        self.assertTrue(change(*self.job,self.v,'revoke'))
        self.assertFalse(change(*self.job,self.v,'approve',until=200))
        self.assertEqual(self.send(),'held')

    def test_edit(self):
        self.approve()
        self.assertTrue(change(*self.job,self.v,'edit',invitation={'guest':'Sam'}))
        self.assertEqual(self.send(),'held')
        self.assertEqual(dispatch(self.path,'meeting',2,lambda:90),'held')

    def test_wrong_owner(self):
        self.assertFalse(change(self.path,'meeting','Sam',1,'approve',until=200))
        self.assertEqual(self.send(),'held')

    def test_rollback(self):
        import sqlite3
        self.approve()
        with write(self.path) as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON outbox BEGIN SELECT RAISE(ABORT,'offline'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.send()
        with write(self.path) as db:
            db.execute('DROP TRIGGER fail')
        self.assertEqual(self.send(),'queued')

    def test_approval_cannot_extend_same_version(self):
        self.approve()
        self.assertFalse(change(*self.job, self.v, 'approve', until=200))
        self.assertEqual(self.send(101), 'held')
        self.assertTrue(change(*self.job, self.v, 'edit', invitation=self.draft))
        version, draft = review(*self.job)
        self.assertEqual((version, draft), (2, self.draft))
        self.assertTrue(change(*self.job, version, 'approve', until=200))
        self.assertEqual(dispatch(self.path, 'meeting', version, lambda: 101), 'queued')

    def test_invitation_in_article(self):
        import json
        job = self.path, 'project-review', 'organiser'
        original = {'guests': ['Alex', 'Priya'], 'start': 'Wednesday 10:00 Europe/London'}
        propose(*job, original)
        self.assertEqual(review(*job), (1, original))
        self.assertTrue(change(*job, 1, 'approve', until=100))
        revised = dict(original, guests=['Alex', 'Priya', 'Sam'])
        self.assertTrue(change(*job, 1, 'edit', invitation=revised))
        self.assertFalse(change(*job, 1, 'approve', until=200))
        for version in (1, 2):
            self.assertEqual(dispatch(*job[:2], version, lambda: 90), 'held')
        self.assertEqual(review(*job), (2, revised))
        self.assertTrue(change(*job, 2, 'approve', until=100))
        self.assertEqual(dispatch(*job[:2], 1, lambda: 90), 'held')
        self.assertEqual(dispatch(*job[:2], 2, lambda: 90), 'queued')
        with write(self.path) as db:
            rows = db.execute('SELECT version, payload FROM outbox').fetchall()
        self.assertEqual([(v, json.loads(data)) for v, data in rows], [(2, revised)])

    def test_claim_is_cutoff(self):
        self.approve()
        self.assertEqual(self.send(), 'queued')
        self.assertFalse(change(*self.job, self.v, 'revoke'))
        self.assertFalse(change(*self.job, self.v, 'edit', invitation={'guest': 'Sam'}))
        self.assertEqual(self.send(), 'held')

    def test_unapproved_job(self):
        self.assertEqual(self.send(), 'held')
        with write(self.path) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM outbox').fetchone(), (0,))
