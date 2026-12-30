# Verification

Last run on 2026-12-29, on Windows 11 with Docker Desktop (7.6 GB of memory for containers).

| What | Command | Result |
|---|---|---|
| Unit, contract and integration tests | `./lab test` | 36 passed, with real PostgreSQL and RabbitMQ |
| Shared library | `./lab groovy` | Passed |
| Static checks | `./lab lint` | ShellCheck, Helm, kubeconform and 6 Terraform tests passed |
| Behaviour and contract | `./lab e2e` | Passed |
| RabbitMQ stopped | `./lab e2e` | 50 declarations accepted during the outage, 50 assessed afterwards |
| Telemetry | `./lab e2e` | Metrics and logs received by the Datadog test server |
| Backup | `./lab e2e` | Restored into a new database, with the same number of rows in every table |
| Istio policies | `./lab mesh` | The API cannot reach RabbitMQ; a pod outside the mesh cannot reach the API |
| Release | Jenkins, `main` | Canary at 0%, checked, 26% measured with weight 25%, promoted |
| Automatic abort | Jenkins, `main` | A canary that could not be checked was removed; the stable version kept serving |
| Rollback | `./lab deploy` | Previous version serving after 77 seconds |
| SonarQube | Jenkins, branch | Gate passed; 73.5% coverage, 0 bugs, 0.0% duplication |
| Checkmarx KICS | `./lab kics` | No HIGH or CRITICAL left, apart from 11 lines marked in the files |
| AWS | `./lab aws`, `./lab aws production` | Staging: 68 resources applied and destroyed. Production: applied, refuses to be destroyed |

## What needs care when reading this

- **SonarQube and the release ran separately.** The computer did not have memory for the cluster and SonarQube at the
  same time. The analysis ran on a branch; the releases ran without it, and Jenkins marked them as unstable for that
  reason. On a first analysis the gate has no earlier version to compare new code with, so it is a weak test.
- **SonarQube still lists findings that were accepted:** the API listens on every interface of its container, the
  heartbeat file is in the container's own `/tmp`, the lab Jenkins runs as root, and the backup bucket has no access log.
- **KICS 2.2.3 fails to run one of its own 1,882 queries** (`volume_mount_with_os_directory_write_permissions`).
- **The emulator has gaps.** A second Terraform plan should be empty. In moto, 5 resources always show a difference,
  because it does not store every attribute. The script lists them and fails on any other.

## What the checks caught during development

- **The certificate script failed without saying so:** errors were hidden, and the OpenSSL of Git for Windows cannot
  read `<(...)`. It now uses files and shows its errors.
- **The canary check passed without testing anything.** It measured the traffic before ArgoCD had applied the split and
  reported "0%, no errors". It now waits for the split and fails if the share is wrong.
- **Jenkins used the IPv6 address of the gateway,** which does not listen there. The canary was aborted, as it should be.
- **The first rollback instructions were wrong.** Reverting the promotion commit brings the canary back instead of
  leaving it. That is why `./lab deploy` exists.
- **The Istio chart repository answers 403,** because its Google Cloud project was deleted. The charts now come from the
  official release on GitHub, checked against its checksum.
- **The first run on GitHub Actions failed in three jobs that passed on the laptop.** The readiness check of RabbitMQ
  ran as root and, on a fast machine, created the Erlang cookie before the server, which then could not read it. Git
  refused a repository that belongs to another user, and the lab's Git server refused a push from a shallow clone.
  One script had no execute permission in Git, which Windows does not show.
