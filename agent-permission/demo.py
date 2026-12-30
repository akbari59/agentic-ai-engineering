from tempfile import TemporaryDirectory
from pathlib import Path
from gate import setup, propose, review, change, dispatch, write

with TemporaryDirectory() as folder:
    db = Path(folder)/'calendar.db'
    setup(db)
    job = (db, 'meeting-42', 'organiser')
    propose(*job, {'guests':['Alex', 'Priya'], 'start':'Wednesday 10:00 Europe/London'})
    version, draft = review(*job)
    print('Review', version, draft)
    # Stand-in for the organiser approving this exact version in a trusted UI.
    change(*job, version, 'approve', until=100)
    # Uncomment the next line to invalidate the approval.
    # change(*job, version, 'edit', invitation={'guests':['Alex', 'Priya', 'Sam'], 'start':'Wednesday 10:00 Europe/London'})
    for attempt in range(2):
        print(dispatch(db, 'meeting-42', version, lambda:90))
    with write(db) as conn:
        print('Outbox', conn.execute('SELECT * FROM outbox').fetchall())
