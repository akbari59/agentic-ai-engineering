"""Python 3.10+. Local, synthetic policy comparison. No LLM, network or real invitations.
Run with python dispatch_test.py. Two threads deliver each job to a simulated sender.
One SQLite transaction records a claim AND a local send intent, never a remote API call.
"""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from tempfile import TemporaryDirectory
from pathlib import Path

def trial(filename, policy, cases):
    with sqlite3.connect(filename) as db:
        db.executescript("""
        CREATE TABLE jobs(id INTEGER PRIMARY KEY, approved_version INT,
          current_version INT, revoked INT, claimed INT DEFAULT 0);
        CREATE TABLE intents(job INT, version INT);
        """)
        db.executemany('INSERT INTO jobs VALUES(?,1,?,?,0)',
                       [(i,2 if case=='added' else 1,case=='revoked') for i,case in enumerate(cases)])
    barrier = Barrier(2)
    def deliver():
        conn = sqlite3.connect(filename, timeout=10)
        try:
            for i in range(len(cases)):
                barrier.wait(timeout=15)
                with conn:
                    conn.execute('BEGIN IMMEDIATE')
                    approved,current,revoked=conn.execute(
                        'SELECT approved_version,current_version,revoked FROM jobs WHERE id=?',(i,)).fetchone()
                    # All messages carried approved=True at enqueue. Edits increment the version.
                    if policy!='flag' and (approved!=current or revoked):
                        continue
                    if policy=='claim' and not conn.execute(
                        'UPDATE jobs SET claimed=1 WHERE id=? AND claimed=0',(i,)).rowcount:
                        continue
                    conn.execute('INSERT INTO intents VALUES(?,?)',(i,current))
        finally:
            conn.close()
    with ThreadPoolExecutor(2) as pool:
        for future in [pool.submit(deliver) for _ in range(2)]:
            future.result()
    counts=dict(db.execute('SELECT job,count(*) FROM intents GROUP BY job'))
    db.close()
    valid=[counts.get(i,0) for i,c in enumerate(cases) if c=='valid']
    blocked=[counts.get(i,0) for i,c in enumerate(cases) if c!='valid']
    return (sum(counts.values()),sum(x>0 for x in blocked),sum(max(0,x-1) for x in valid),valid.count(1)+blocked.count(0))

if __name__=='__main__':
    cases=['valid']*60+['added']*20+['revoked']*20
    print('policy, intents, invalid jobs accepted, extra valid intents, correct jobs')
    with TemporaryDirectory() as tmp:
        for policy,expected in [('flag',(200,40,60,0)),('version',(120,0,60,40)),('claim',(60,0,0,100))]:
            result=trial(Path(tmp)/policy,policy,cases)
            print(policy,*result,sep=', ')
            assert result==expected
