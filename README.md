# Agentic AI Engineering

Reproducible experiments by [Mohammad Akbari, PhD](https://akbari.ai/) on building reliable AI agents.

## Who Gave the Agent Permission?

[Read the article](https://akbari.ai/insights/who-gave-the-agent-permission/) · [Follow the guide](agent-permission/README.md)

Two workers receive the same booking request. Can they reject a changed invitation, respect a revoked approval and record exactly one instruction for each valid booking?

Run the local simulation with Python 3.10 or newer and SQLite. No API keys, external packages or calendar access are needed.

```sh
cd agent-permission
python demo.py
python -m unittest -v
python dispatch_test.py
```

| Policy | Invalid jobs accepted | Extra instructions for valid jobs | Correct jobs |
| --- | ---: | ---: | ---: |
| Approval flag | 40 | 60 | 0/100 |
| Version and revocation checks | 0 | 60 | 40/100 |
| Same checks plus an atomic claim | 0 | 0 | 100/100 |

Every job is deliberately delivered twice. These results describe local outbox decisions under this synthetic workload. The experiment does not call a model or send invitations. External delivery, rate limits and recovery after a provider timeout need separate tests.
