# Design decisions

**Outbox instead of publishing from the API.** The declaration and the note "publish this" are saved in one database
transaction. If RabbitMQ is down, requests are still accepted and nothing is lost. The cost is one more process, the
relay, and messages that can arrive twice. The worker locks the row and ignores a declaration that is already assessed.

**RabbitMQ instead of Kafka.** Each declaration is a task for one worker, with retries and a dead-letter queue. There is
no history to replay to several consumers. RabbitMQ is also what Amazon MQ offers as a managed service.

**Invalid states are refused by the database.** Two rates for the same chapter on the same day would make a tax
ambiguous, so an exclusion constraint makes them impossible. Check constraints keep status and assessment consistent.

**The contract is a file, not generated.** The API serves `api/openapi.yaml`. Tests compare its paths, fields and limits
with the code, and the end-to-end checks validate every response against it.

**Jenkins has no access to the cluster.** It commits to a repository that ArgoCD follows, then checks the result through
the gateway, as a client would. A stolen Jenkins credential cannot read cluster secrets.

**One version for image and chart.** They are tested together and released together. During a canary the chart is
already the new one, so a chart change must also work with the previous image.

**Migrations run before the new version starts.** Both versions use the same database during a canary, so a migration
must not break the previous version: add first, remove in a later release.

**TLS inside the mesh for RabbitMQ too.** Istio already encrypts traffic between pods. RabbitMQ still uses its own TLS,
because Amazon MQ accepts nothing else, and a difference between lab and production is a bug waiting to happen.

**KICS runs without network.** In April 2026 malicious images were published in the official `checkmarx/kics`
repository. The image is pinned by digest, has no network, and receives only a copy of the files tracked by Git.

**An OCI registry instead of JFrog in the lab.** Artifactory with Docker support asks each person to accept its licence
and needs several GB of memory. The pipeline uses only standard OCI operations, plus the JFrog promotion API when
`JFROG_URL` is set.

## Using the paid services

Set these before `./lab jenkins`, or in the environment of your own Jenkins:

| Service | Variables |
|---|---|
| JFrog | `JFROG_URL`, `JFROG_USER`, `JFROG_TOKEN`; repositories `docker-dev-local` and `docker-prod-local`. In `ci/casc.yaml`, point `REGISTRY_PUSH` and `REGISTRY_PULL` to `<host>/docker-dev-local` and remove `REGISTRY_CA_FILE` |
| Checkmarx One | `CX_BASE_URI`, `CX_APIKEY`, and the `cx` command on the Jenkins agent |
| Datadog | The agent with [`deploy/datadog-values.yaml`](../deploy/datadog-values.yaml), `datadog.enabled=true` in the chart, and `infra/datadog` |
| AWS | `infra/aws` with an S3 backend, and [`deploy/values-aws.yaml`](../deploy/values-aws.yaml). This costs money: at least a cluster, two nodes, a NAT gateway, a database and a broker |

## Limits of the lab

One node, one PostgreSQL and one RabbitMQ without replicas. Jenkins runs as root and controls Docker, which is only
acceptable on your own computer. The API has a single key, without users or permissions. The rates are invented.
