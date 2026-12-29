# Alfândega

**English** · [Português (Brasil)](README.pt-BR.md)

*Alfândega* is Portuguese for "customs". It is a fictional customs service for parcels, and its delivery pipeline
works the same way: nothing enters the cluster without being inspected.

A client declares a parcel. The service calculates duty and VAT, releases ordinary goods and holds the rest for a
person to decide. A change to the code goes through tests, SonarQube, Checkmarx KICS and a canary release before it
receives all the traffic. Everything runs on one computer with Docker, without paid accounts.

```mermaid
flowchart LR
  subgraph delivery [How a change arrives]
    git[Git push] --> jenkins[Jenkins<br/>tests · SonarQube · KICS]
    jenkins -->|image and chart| registry[(OCI registry<br/>or JFrog)]
    jenkins -->|one commit per step| config[Config repository]
    config --> argo[ArgoCD]
  end
  subgraph cluster [Kubernetes with Istio]
    gateway[Gateway · TLS] -->|75%| stable[API]
    gateway -->|25%| canary[API canary]
    stable & canary --> db[(PostgreSQL)]
    db -->|outbox| relay[Relay] -->|AMQP over TLS| mq{{RabbitMQ}} --> worker[Worker] --> db
  end
  registry --> argo --> cluster
  client([Client]) --> gateway
```

## Run it

Needs Docker with Compose and Bash (on Windows, Git Bash). Every other tool runs in a container.

```bash
./lab up        # the service, RabbitMQ, PostgreSQL and the Datadog agent
./lab e2e       # behaviour, a RabbitMQ outage, telemetry, and a backup that is restored to check it
```

The API is at <http://localhost:8088/docs>. Its key is `API_KEY` in `.env`, which is created with random values.

The full platform needs about 4 GB of free memory, and 2 GB more for SonarQube:

```bash
./lab cluster   # Kubernetes, Istio, ArgoCD, a Git server and a registry
./lab sonar     # optional, before Jenkins
./lab jenkins   # http://localhost:8085
./lab push      # send your last commit: the pipeline releases it as a canary
./lab destroy   # remove everything
```

`./lab` without arguments lists all the commands.

## What is in here

| Area | What | Where |
|---|---|---|
| Services | Python: HTTP API, outbox relay and worker, in one image | [`app/`](app) |
| Contract | OpenAPI 3.1 written first; tests fail if the code and the contract disagree | [`api/openapi.yaml`](api/openapi.yaml) |
| SQL | Migrations, constraints that make invalid states impossible, window-function report, operational queries | [`db/`](db) |
| Messaging | RabbitMQ with quorum queues, publisher confirms, dead-letter queue and replay; TLS only, as on Amazon MQ | [`broker.py`](app/alfandega/broker.py) |
| Kubernetes | Helm chart with a values schema; Istio gateway, strict mTLS, deny-by-default policies, weighted canary | [`deploy/chart`](deploy/chart) |
| GitOps | ArgoCD app of apps, restricted project, chart pulled from the registry | [`deploy/`](deploy) |
| CI/CD | Jenkins configured as code, multibranch pipeline, Groovy shared library with unit tests | [`Jenkinsfile`](Jenkinsfile), [`ci/`](ci) |
| Code quality | SonarQube quality gate, Checkmarx KICS that fails on HIGH and CRITICAL | [`scripts/`](scripts) |
| AWS | Terraform: VPC, EKS, RDS, Amazon MQ, Secrets Manager, KMS, S3, IAM roles per service account | [`infra/aws`](infra/aws) |
| Monitoring | Datadog metrics, JSON logs, and monitors as Terraform, each with a runbook | [`infra/datadog`](infra/datadog), [`docs/runbooks.md`](docs/runbooks.md) |
| TLS | Private CA, certificates and expiry check in Bash | [`scripts/certs.sh`](scripts/certs.sh) |
| JFrog | Login, publishing and promotion between repositories, with a digest check | [`scripts/jfrog.py`](scripts/jfrog.py) |

## How a release works

1. Every branch is tested and inspected. Only `main` continues.
2. Jenkins publishes the image and the chart with one version, such as `1.0.4-ge0b8859`.
3. It commits "canary at 0%" to the config repository. ArgoCD applies it. The end-to-end checks reach the canary with
   the header `x-canary: always`, while clients still use the previous version.
4. It commits "canary at 25%", sends 300 requests, and fails on any error or if the split is not really 25%.
5. It commits "promote", or "abort" if any step failed. Jenkins has no access to the cluster: `git log` of the config
   repository is the deployment history.

## What is verified and what is not

| | |
|---|---|
| **Runs for real, on one computer** | The service, RabbitMQ over TLS, Istio policies, ArgoCD, the Jenkins pipeline with canary, promotion and automatic abort, SonarQube, KICS, backup and restore |
| **Real client, simulated server** | The official Datadog agent sends to Datadog's own test server. Terraform applies and destroys all the AWS resources in [moto](https://github.com/getmoto/moto), an emulator: this proves that they fit together, not that AWS accepts every value |
| **Written, not executed** | JFrog (promotion tested against a stand-in server), Checkmarx One and the Datadog monitors on a real account, because they need a licence or an account. Nothing was created on AWS |

The evidence is in [`docs/verification.md`](docs/verification.md), including what the tests caught.

[Design decisions](docs/decisions.md) · [Runbooks](docs/runbooks.md) · [Verification](docs/verification.md) · [MIT license](LICENSE)
