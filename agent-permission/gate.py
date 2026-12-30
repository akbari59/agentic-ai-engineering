"""Local dispatch boundary. Trusted callers supply authenticated identities."""
import json
import sqlite3
from contextlib import contextmanager


@contextmanager
def write(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    try:
        db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def setup(path):
    with write(path) as db:
        db.execute('''CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY NOT NULL, owner TEXT NOT NULL,
            version INTEGER NOT NULL, payload TEXT NOT NULL,
            expires INTEGER, claimed INTEGER NOT NULL DEFAULT 0)''')
        db.execute('''CREATE TABLE IF NOT EXISTS outbox(
            id TEXT PRIMARY KEY NOT NULL, version INTEGER, payload TEXT)''')


def propose(path, key, owner, invitation):
    # Expose only this operation to the planning component.
    with write(path) as db:
        db.execute('INSERT INTO jobs VALUES(?,?,1,?,NULL,0)',
                   (key, owner, json.dumps(invitation)))


def review(path, key, owner):
    with write(path) as db:
        row = db.execute('SELECT version,payload FROM jobs WHERE id=? AND owner=?',
                         (key, owner)).fetchone()
        if not row:
            raise PermissionError
        return row[0], json.loads(row[1])


def change(path, key, owner, version, action, *, invitation=None, until=None):
    # Called by a trusted UI only. A review of v1 can never approve v2.
    if action == 'edit' and invitation is not None:
        update, args = 'version=version+1,payload=?,expires=NULL', (json.dumps(invitation),)
    elif action == 'approve' and type(until) is int:
        # Fix the first approval's deadline. Renewals require a fresh revision.
        update, args = 'expires=?', (until,)
    elif action == 'revoke':
        update, args = 'expires=NULL,version=version+1', ()
    else:
        raise ValueError('Invalid action or missing parameter')
    with write(path) as db:
        where = ' WHERE id=? AND owner=? AND version=? AND claimed=0'
        if action == 'approve':
            where += ' AND expires IS NULL'
        return bool(db.execute('UPDATE jobs SET ' + update + where,
                               (*args, key, owner, version)).rowcount)


def dispatch(path, key, version, clock):
    # This commits an intent only. No network calls inside the transaction.
    with write(path) as db:
        changed = db.execute('''UPDATE jobs SET claimed=1
            WHERE id=? AND version=? AND claimed=0 AND expires>?''',
            (key,version,clock())).rowcount
        if not changed:
            return 'held'
        db.execute('INSERT INTO outbox SELECT id,version,payload FROM jobs WHERE id=?',(key,))
        return 'queued'
