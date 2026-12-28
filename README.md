# Auralis Enterprise

**End-to-end agentic workforce | governed resolution, assurance and growth intelligence**

A new integrated proof of concept, preserving both upstream repositories. The business goal is to solve customer service issues once, verify the repair, reuse proven capabilities and identify relevant recommendations only when allowed.

## Run at zero cloud cost

Python 3.12 recommended. From the repository root:

```sh
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

On Windows set `$env:PYTHONPATH="backend"` before executing the uvicorn command without the prefix. Open http://127.0.0.1:8000/technical.html for the local chat. [GitHub Pages](https://dharamdeep.github.io/auralis-enterprise/) serves the concept and read-only execution evidence, not the Python backend. Use synthetic data only.

1. Select successful resolution, then report a sync issue.
2. Inspect the stable operation key (case ID), independent verification and single provider effect.
3. Confirm fixed; explicitly opt into offers or decline. The actual CX Growth model is called only if central policy permits it; the holdout can suppress an offer.
4. Start a lost-ack chat, then a conflicting-verification chat. Observe reconcile-first and blocked commercial activity.
5. Complete two successful confirmed chats, then qualify a Genesis candidate. The fixture suite runs on the backend; it never auto-publishes.

## Architecture maturity

| Layer | Implemented / tested locally | Target or not validated |
|---|---|---|
| Edge | Browser → FastAPI; Lex V2-shaped Lambda handler tested against HTTP and sandbox-native adapters | Amazon Connect live chat; Lex deployed hook; real identity |
| Control | Deterministic orchestration, synthetic session-scoped profiles, central default-deny commercial gate | OIDC/ABAC, policy service, LLM gateway, signed registry |
| Execution | SQLite provider/case ledger, reservation/read-back; cloud CAS state machine tested with in-memory adapter (DynamoDB API shape) | Temporal/PostgreSQL cluster, outbox, fencing, provider APIs, live handoff SLA |
| Customer intelligence | CX Growth profile schema, SQLite CDP, actual propensity model; consent fixes | Apache Unomi adapter/Compose included but not run here; Adobe AEP integration not validated |
| Learning | Auralis Genesis declarative candidate with two confirmed cases, seven fault fixtures and semantic dedup | Real reviewers, signature/canary/retirement automation |

No autonomous production writes, real identity, revenue or workforce reduction is proven. The single-process local coordinator is not crash-atomic across CDP/case/request databases; it does not establish exactly-once delivery in a cluster. The provider is synthetic, not a real sync SaaS API. Intent matching is deterministic, not an LLM. Unsupported intents signal handoff; no staffed queue is connected. Auralis's existing handoff state is local only. The frontend is intentionally limited to local use.

## Apache Unomi option (no cloud)

Install Docker yourself if available; images are large. Run `docker compose -f platform/docker-compose.yml up -d` then wait for the cluster to become available. Start app with `CUSTOMER_PLATFORM=unomi PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000`. Unlike the original fallback logic, this integration refuses to start when explicitly requested Unomi is unavailable. The included Compose has local-only ports and demo credentials; do not expose it. Run `PYTHONPATH=backend python scripts/smoke_unomi.py` to verify an actual profile roundtrip and event. This workspace has no Docker runtime; the smoke test is not currently passing because Unomi is not reachable. Unomi and AEP are distinct CDPs; this is an architectural analogue not an AEP equivalence or certification.

## Amazon Connect
See [sandbox runbook](aws/README.md). The preferred sandbox-native path is Connect → Lex → Lambda → DynamoDB, with the shared policy, execution contract, and CX Growth scoring packaged inside Lambda. It does not require a public tunnel or local backend. The cloud orchestration adapter uses conditional session writes and separate synthetic provider receipts; tested locally against a CAS fake and API-shape stub, not a real DynamoDB cluster. The two runtimes share policy/scoring and a verification contract, not a common distributed ledger. Cloud Genesis and live Unomi integration remain pending. No cloud resources have been created by this project.

Build ZIP offline: `python3 aws/build_package.py`. GitHub CI uploads it as an artifact. `bash aws/deploy_sandbox.sh` defaults to package-only. Only run the explicit deployment documented in the runbook inside a verified free workshop. AWS bot and contact flow are configured manually unless the workshop permits exports/imports.


## Tests

```sh
PYTHONPATH=backend:aws python -m unittest discover -s tests -v
node --check docs/app.js
PYTHONPATH=backend python scripts/capture_evidence.py
python aws/build_package.py
```

Windows: `$env:PYTHONPATH="backend;aws"` first. Dependencies are in requirements.txt.

## Attribution and changes

- Auralis: [Dharamdeep/auralis @ e27a1c3](https://github.com/Dharamdeep/auralis/tree/e27a1c3e8798824a6a960bc19fd30d26db1de74c), reused assurance, execution contract and Genesis. Independent read-back additionally checks current provider state.
- CX Growth: [saurabh-oss/cx-growth @ 8422e07](https://github.com/saurabh-oss/cx-growth/tree/8422e070dbb4c801a628c13cfcc14272ce7ccebb), reused actual scoring, catalogue, customer profiles/CDP, brand defaults and Unomi Compose. Changed missing/invalid marketing consent to default-deny and added a central veto before scoring. Unused upstream NLU was not copied into the runtime.
- Original MIT notices retained in [licenses](licenses/). Original upstream repositories are not changed.
