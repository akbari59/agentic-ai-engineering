# One approval, one send intent

Mohammad Akbari, PhD · [Who Gave the Agent Permission?](https://akbari.ai/insights/who-gave-the-agent-permission/)

You have a calendar assistant that proposes meetings. Two workers can receive the same job. Your goal is to accept the approved invitation once, even when a second worker arrives, and hold any revised invitation for review.

## 1. Run a booking

Open a terminal in the directory containing demo.py. Use Python 3.10 or newer with SQLite support. On Windows, substitute py for python. Everything runs locally in a temporary database. No package installation, account, API key or outbound connection is needed.

    python demo.py

Look for “queued”, then “held”, then one row in Outbox. The row records an instruction to send. Nobody receives an invitation. Opening demo.py shows the entire lifecycle. Each run starts fresh.

## 2. Put the model on the proposal side

Open gate.py and follow propose and review. In your own adapter, replace the sample invitation with a validated proposal from your planner. Generate the job ID on the server and derive the owner from the signed-in session. Pass the planner only the fields it needs.

    propose(db, job_id, owner, invitation)
    version, draft = review(db, job_id, owner)

Display that draft to the owner with its recipients, time zone, subject and body. Keep the version in the review form. Only the trusted approval handler should call change with that version. The demo simulates the human click. Never let the planner call change, submit its own owner identity or open the database.

## 3. Break the approval deliberately

Uncomment the edit line in demo.py, save and rerun. Sam has joined the meeting. Expect “held” twice and an empty outbox. In change, editing increments the version and clears expiry in one write. Even a delayed approval from an old browser tab cannot authorise the new guest list.

The first approval fixes the expiry for that revision. To renew an expired invitation, make a new revision with edit (even if its content is unchanged), display it to the owner and request a fresh approval. A previously claimed job cannot be edited or revoked here.

Undo the edit. Change lambda:90 to lambda:100. Approval expires at tick 100, so equality also blocks the job. The demo uses a controllable clock. A real service supplies its own trusted time and limits approval lifetime.

## 4. Make two workers compete

    python -m unittest -v test_gate.TestGate.test_concurrent

A barrier releases two threads against separate SQLite connections. The worker receiving a job knows only its ID and version. Read dispatch in gate.py. The transaction takes a write lock before it checks the clock. The conditional update can match only an unclaimed row with a live approval for that version.

    UPDATE jobs SET claimed=1
    WHERE id=? AND version=? AND claimed=0 AND expires>?

One matched row permits insertion into the outbox. Zero means stop. A missing approval has NULL expiry and cannot pass. The insert copies the payload from the stored row, so a worker cannot substitute new recipients. The outbox primary key adds a second check. SQLite serialises writers here. A saturated writer can time out, which must surface as an error.

## 5. Force a failure between the two writes

    python -m unittest -v

Expect ten passing tests. In test_rollback a database trigger rejects the outbox insert after the claim. The transaction rolls back both writes. After removing the trigger the same job succeeds. If you commit the claim separately in a disposable copy, the retry will be held and the test will fail. Restore the original transaction before continuing.

## 6. Reproduce the companion article

    python dispatch_test.py

This separate simulation compares three policies on deliberately duplicated jobs. Read the last column. Expect 0, 40 and 100 correct decisions. The workload tests correctness under duplication. It does not measure throughput or predict the frequency of production failures.

## 7. Decide what must change before deployment

The local example trusts its callers. It retains the current draft and a snapshot at claim time. A full history of revisions requires separate storage. An actual service must authenticate the reviewer, enforce tenant isolation and check current rights at dispatch. Restrict the model to a proposal interface. Treat a claim as the cancellation cutoff in this design.

A separate sender should read pending outbox records, persist a stable provider ID before calling the calendar and reconcile timeouts against that ID. Test a lost reply after event creation. Check invitations and notifications separately. This exercise ends at the outbox. It implements no provider, distributed queue or identity service.

For a larger workload, port the conditional update and insert together to the target database. Repeat the concurrency and rollback tests against that database. Measure lock waits and the oldest queued job under load before adding workers.

Further reading

https://www.sqlite.org/lang_transaction.html

https://developers.google.com/workspace/calendar/api/guides/create-events
