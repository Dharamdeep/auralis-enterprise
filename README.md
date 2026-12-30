# Auralis Enterprise

**Autonomous Resolution and Lead Intelligence System — a governed digital workforce that resolves, remembers and learns to automate.**

Auralis Enterprise combines [Auralis](https://github.com/Dharamdeep/auralis) with [CX Growth](https://github.com/saurabh-oss/cx-growth) to bring customer support, resolution assurance, customer intelligence, intelligent lead capture and Automation Genesis into one integrated proof of concept (POC).

**Latest milestone:** Live Amazon Connect, Amazon Lex and Apache Unomi integration demonstrated on 28 December 2026, using synthetic customer data.

## Explore the project

- **[Leadership website](https://dharamdeep.github.io/auralis-enterprise/)** — business proposition and end-to-end operating model.
- **[Recorded live demo](https://dharamdeep.github.io/auralis-enterprise/live-demo.html)** — 3 min 31 sec, four customer journeys with subtitles.
- [Architecture in plain language](https://dharamdeep.github.io/auralis-enterprise/architecture.html) — how the workforce and technology connect.
- [Scaling architecture](https://dharamdeep.github.io/auralis-enterprise/scaling.html) — proposed AWS serverless deployment.
- [Technical details and local execution evidence](https://dharamdeep.github.io/auralis-enterprise/technical.html) — evidence, fault scenarios and local prototype.

- **[Proactive support POC](https://dharamdeep.github.io/auralis-enterprise/proactive.html)** — interactive evidence replay of event-triggered recovery, independent verification, safe handoff and repeat-signal suppression.

## Proactive support — zero additional cloud spend

The local sample application emits standard OpenTelemetry log records on each failed attempt. The OpenTelemetry Python SDK exports these as OTLP/HTTP protobuf to a loopback event gateway. The gateway validates the registered demo product/customer, normalizes the event and queues it for the existing Auralis worker. After three distinct failures, the worker initiates one approved repair and independently checks a fresh product operation before preparing a message or specialist handoff.

**Actual Collector proof:** a local OpenTelemetry Collector was run with three interleaved, isolated sample applications (file copy, HTML report export and local notification-draft spool). Each delivered three failure events and one fresh verification event through the same Collector and gateway. The existing recovered and unresolved sync scenarios also passed. See [captured evidence](docs/telemetry-evidence.json) and [Proactive support](https://dharamdeep.github.io/auralis-enterprise/proactive.html). These are local synthetic applications, not live customer systems.

Run the local POC without cloud services:

```bash
PYTHONPATH=backend python -m event_proactive
PYTHONPATH=backend python -m event_proactive --output docs/proactive-event-evidence.json
PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/proactive.html and click **Sync files** in the sample app. The repair starts only when the background consumer detects repeated product failure events. The GitHub Pages site replays captured real Collector execution evidence; it does not host the Python worker. The local browser defaults to SDK → OTLP gateway without requiring Collector installation. The synthetic customer, isolated toy product, local specialist queue and notification drafts are not production systems. The existing `proactive` CLI remains available for assurance fault-injection tests.

To run the actual Collector path, install the official OpenTelemetry Collector binary (the tested release archive is 0.120.0; verify its official checksum). The easiest way to start the local browser demo is `bash scripts/run_telemetry_demo.sh` after installing requirements. Alternatively, for manual capture, in one terminal:

```bash
export AURALIS_TELEMETRY_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
otelcol --config platform/otel-collector.yaml
```

In another terminal, set the same token privately, then run:

```bash
PYTHONPATH=backend python scripts/capture_telemetry.py --output /tmp/auralis-telemetry.json
# Or run the existing browser demo through the Collector:
AURALIS_OTEL_COLLECTOR=1 PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Both ports bind to loopback; keep the synthetic demo local and do not expose it to the internet. The Collector forwards synchronously in this proof. If telemetry delivery cannot be confirmed, the demo reports failure rather than a successful outcome. For enterprise deployments, existing monitoring tools can feed the event gateway using authenticated adapters. Prometheus/Alertmanager integration, durable queues, production identity mapping and repair APIs are not implemented in this POC.

Optional local Unomi mode (requires the existing Docker Compose platform):

```bash
PYTHONPATH=backend python -m event_proactive --unomi --scenario recovery
AURALIS_PROACTIVE_UNOMI=1 PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

This writes a uniquely named synthetic profile and events to the configured local Unomi instance and reads history back without silently falling back to SQLite. The optional new event-driven Unomi path has not been live-tested. The separate recorded Amazon Connect–Unomi demonstration is unchanged.

Enterprise architecture: instrument product applications or connect existing monitoring systems → authenticated event ingress → durable queue → customer/service identity correlation and customer history → Auralis policy, approved repair and independent verification → customer notification or staffed specialist queue. The current local POC uses an in-process queue, bounded demo sessions and deterministic rules, not hosted telemetry, a durable cross-process bus or deployed LLM agents. Production requires authorization, durable deduplication, secure identity mapping, independent product checks and consent-aware messaging.

## Why Auralis?

Traditional support teams repeatedly resolve similar issues. Traditional automation depends on someone building a new workflow in advance. Customer support and commercial intelligence are often disconnected.

Auralis brings these together in a governed cycle:

1. **Understand:** Recognize customer intent and retrieve customer context.
2. **Resolve:** Select an approved action or guide the customer through a new problem.
3. **Assure:** Independently verify the result, reconcile uncertainty and obtain customer confirmation.
4. **Grow:** Identify relevant opportunities across support journeys, respect consent and record qualified interest.
5. **Learn:** Turn successful new resolutions into reviewable automation candidates for future reuse.

The differentiator is **Automation Genesis**: when no approved automation exists, capture a successful resolution as a candidate, qualify it against safety tests, obtain approval and make it available for future reuse. Candidate creation is demonstrated; local qualification is implemented, and production approval/publication/reuse remains a next-stage capability.

## Live Amazon Connect + Apache Unomi demonstration

The recording shows four successive conversations with one fictional customer in a real Amazon Connect workshop instance. Amazon Lex recognizes customer intent; live Auralis code retrieves and updates the customer profile, history and consent in an actual Apache Unomi instance.

| Journey | Customer situation | Demonstrated outcome |
|---|---|---|
| Recovery and repair | Project files will not sync | Approved synthetic repair, verification and customer confirmation; relevant storage interest identified |
| Automation Genesis | Downloaded PDF opens blank | Guided resolution, confirmed working steps and a candidate recorded for review; consent withdrawal respected |
| Intelligent growth | Team is running out of storage | Buying intent recognized, previous consent remembered, fresh permission obtained and lead recorded |
| Specialist review | Customer is locked out | No unauthorized account changes; specialist request recorded with customer context and offers paused |

### What is real, and what is simulated?

| Component | Status |
|---|---|
| Amazon Connect | Live AWS workshop instance and published contact flow |
| Amazon Lex | Live intent recognition |
| Auralis orchestration | Live Python code executed on a local computer connected to AWS |
| Apache Unomi | Live customer profile, history, consent and event read/write during the recorded journeys |
| Customer data | Fictional customer and scripted chat inputs; synthetic data only |
| Backend repair | Simulated service repair because the temporary workshop did not permit hosting the real repair service |
| Genesis, lead and specialist outcomes | Candidate, consent-led opportunity and specialist review records saved; no production automation publication, CRM delivery or staffed queue assignment |

The video is a recording of the live integration, not an interactive production service. The login and idle waiting were edited out. The workshop is temporary; the recording does not imply that its resources remain active.

## Architecture

### Recorded integration

```mermaid
flowchart LR
    C[Customer] --> AC[Amazon Connect]
    AC --> L[Amazon Lex]
    L --> AC
    AC <-->|Intent and reply via AWS API| A[Auralis orchestration]
    A <-->|Profile, history, consent and events| U[Apache Unomi]
    A --> R[Synthetic repair service]
    A --> G[Genesis / lead / specialist records]
```

Amazon Connect and Lex ran in AWS. Auralis and Apache Unomi ran outside AWS on a local computer. The recorded path is distinct from both the local FastAPI prototype and the sandbox-native Lambda/DynamoDB adapter.

### Six coordinated agent roles

| Role | Responsibility |
|---|---|
| Intake and context | Understand the request and retrieve relevant customer history |
| Orchestration and policy | Select a permitted action; block unauthorized operations |
| Resolution | Execute an approved capability or guide the customer |
| Assurance | Independently check outcomes, reconcile uncertainty and escalate when necessary |
| CX Growth | Identify relevant needs and record interest only with consent |
| Automation Genesis | Capture and qualify candidates for future automation |

The current POC implements these responsibilities with deterministic, governed workflows and CX Growth scoring, not independently deployed generative-AI agents. An LLM-powered orchestration layer with controlled tools is an enterprise pilot enhancement.

### Architecture maturity

| Layer | Recorded live / implemented locally | Enterprise target |
|---|---|---|
| Experience | Native Connect chat and Lex routing demonstrated; local browser chat also available | Real identity, authorization and broader channel deployment |
| Customer intelligence | Live Unomi demonstrated; local SQLite CDP, CX Growth profiles and scoring tested | Enterprise CDP hosting, identity mapping, data governance and retention |
| Control | Deterministic orchestration and default-deny commercial policy | OIDC/ABAC, policy service, governed LLM tools and signed capability registry |
| Execution and assurance | Local synthetic provider state change, stable operation key, independent read-back, lost-ack reconciliation, conflicting-verification protection; cloud CAS adapter tested locally | Authorized repair APIs, independent production verification, durable reconciliation, fencing and staffed escalation |
| Growth | Consent-aware lead and outcome records in Unomi; local propensity scoring and holdout | CRM integration, lead delivery and conversion measurement |
| Learning | Candidate recorded during live demo; local qualification from confirmed cases with seven fault fixtures and semantic deduplication | Reviewer workflow, signed approval, canary, publication, reuse and retirement |
| Scalability | Serverless package and DynamoDB API-shape/CAS adapter tested locally | AWS deployment, concurrency and resilience testing, monitoring and operational SLAs |

No production repair, real identity verification, production revenue, workforce reduction or exactly-once delivery in a distributed cluster is proven. The local single-process coordinator is not crash-atomic across CDP, case and request databases. The synthetic provider is not a real SaaS repair API.

## Enterprise scaling strategy

The proposed first deployment is AWS serverless rather than requiring Kubernetes or KEDA:

- **Amazon Connect + Lex:** managed customer conversation and intent routing, subject to service quotas.
- **AWS Lambda:** horizontally scalable Auralis message processing.
- **Amazon DynamoDB:** durable conversation and operation state with conditional writes.
- **Apache Unomi on ECS Fargate:** shared customer memory, backed by an appropriately sized search datastore.
- **Amazon SQS + Lambda:** queue longer-running repairs and protect downstream systems from overload.
- **AWS Step Functions:** orchestrate Genesis qualification and human approval.

Lambda and DynamoDB integration code has been tested locally. Fargate hosting, SQS repair queues, Step Functions workflows and enterprise load testing are proposed, not deployed or validated at scale. Unomi and its search datastore require ongoing capacity and incur costs. Kubernetes/KEDA could be considered if an enterprise already operates Kubernetes or later needs container-based event-driven scaling; they are not prerequisites for the POC.

## Run the local prototype at zero cloud cost

Python 3.12 recommended. From the repository root:

```sh
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

On Windows set `$env:PYTHONPATH="backend"` before running the uvicorn command without the prefix.

Open [http://127.0.0.1:8000/technical.html](http://127.0.0.1:8000/technical.html) for the local chat. GitHub Pages hosts the leadership site and read-only recorded evidence, not the Python backend. Use synthetic data only.

Suggested walkthrough:

1. Select successful resolution and report a sync issue.
2. Inspect the stable operation key (case ID), independent verification and single provider effect.
3. Confirm fixed; explicitly opt into offers or decline. The actual CX Growth model is called only if central policy permits it; the holdout can suppress an offer.
4. Start a lost-ack chat, then a conflicting-verification chat. Observe reconcile-first behavior and blocked commercial activity.
5. Complete two successful confirmed chats, then qualify a Genesis candidate. The backend runs the fault fixture suite; it never auto-publishes.

### Apache Unomi option (local)

The recorded integration used a real Unomi instance. To run the repository's local Unomi option, install Docker if available (images are large):

```sh
docker compose -f platform/docker-compose.yml up -d
# Wait until the cluster is available
PYTHONPATH=backend python scripts/smoke_unomi.py
CUSTOMER_PLATFORM=unomi PYTHONPATH=backend python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

The smoke test verifies a real profile roundtrip and event. Unomi must be reachable; the application refuses to start if Unomi is explicitly requested but unavailable. The included Compose uses local-only ports and demo credentials: do not expose it publicly. The recorded demo used an authenticated integration; do not publish secrets, real customer records, or a raw Unomi admin endpoint.

Unomi and Adobe AEP are distinct CDPs; this is an architectural analogue, not an AEP integration, equivalence claim or certification.

### Alternative AWS sandbox-native adapter

See [AWS sandbox runbook](aws/README.md) for the separate Connect → Lex → Lambda → DynamoDB route. This packages the shared Auralis policy, execution contract and CX Growth scoring inside Lambda and does not require a public tunnel or local backend. The adapter uses conditional session writes and separate synthetic provider receipts, tested locally against a CAS fake and API-shape stub rather than a real DynamoDB cluster. It uses a synthetic cloud CDP, **not** the live Unomi integration shown in the recording. Cloud-native Genesis publication and live production repair remain pending.

```sh
python3 aws/build_package.py
bash aws/deploy_sandbox.sh
```

The deployment script defaults to package-only. GitHub CI uploads the package artifact. Only use the explicit deployment step in the runbook after verifying a free workshop environment, permissions and quotas. Do not use paid resources or broaden workshop roles. Bot and contact flow configuration may require manual setup.

## Tests and evidence

```sh
PYTHONPATH=backend:aws python -m unittest discover -s tests -v
node --check docs/app.js
PYTHONPATH=backend python scripts/capture_evidence.py
python aws/build_package.py
```

Windows: set `$env:PYTHONPATH="backend;aws"` first. Dependencies are in `requirements.txt`.

The local tests and captured execution evidence cover successful resolution, independent verification, lost acknowledgement, conflicting verification, provider failures, consent gates, propensity scoring and Genesis qualification. These are separate from the recorded AWS/Unomi conversation demonstration; neither is a production load test.

## From POC to enterprise pilot

1. Deploy the orchestration service and customer memory in an approved enterprise environment.
2. Integrate one authorized, narrowly scoped real repair API; independently verify provider state and safely reconcile lost acknowledgements.
3. Connect staffed specialist escalation and consent-led CRM lead delivery.
4. Implement a signed Genesis review, qualification, controlled publication and rollback process.
5. Validate security, privacy, resilience, concurrency, service quotas and operational cost before wider rollout.

Measure first-contact resolution, verified autonomous resolution rate, average handling time, repeat contacts, manual interventions, safe escalations, automation adoption, qualified lead conversion and cost per resolved case. These are intended pilot success measures, not achieved production ROI.

## Attribution and changes

- **Auralis:** [Dharamdeep/auralis @ e27a1c3](https://github.com/Dharamdeep/auralis/tree/e27a1c3e8798824a6a960bc19fd30d26db1de74c), reused assurance, execution contract and Genesis. Independent read-back additionally checks current provider state.
- **CX Growth:** [saurabh-oss/cx-growth @ 8422e07](https://github.com/saurabh-oss/cx-growth/tree/8422e070dbb4c801a628c13cfcc14272ce7ccebb), reused actual scoring, catalogue, customer profiles/CDP, brand defaults and Unomi Compose. Changed missing/invalid marketing consent to default-deny and added a central veto before scoring. Unused upstream NLU was not copied into the runtime.
- Original MIT notices retained in [licenses](licenses/). The original upstream repositories are unchanged.

**Auralis Enterprise is a proof of concept using synthetic data, not a production service.**
