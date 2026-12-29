# Alfândega

[English](README.md) · **Português (Brasil)**

Uma alfândega fictícia de encomendas, com um pipeline de entrega que funciona do mesmo jeito: nada entra no cluster sem
passar por inspeção.

O cliente declara uma encomenda. O serviço calcula os impostos, libera mercadorias comuns e retém o resto para uma
pessoa decidir. Uma mudança no código passa por testes, SonarQube, Checkmarx KICS e uma entrega canário antes de
receber todo o tráfego. Tudo roda em um computador com Docker, sem contas pagas.

```mermaid
flowchart LR
  subgraph entrega [Como uma mudança chega]
    git[Git push] --> jenkins[Jenkins<br/>testes · SonarQube · KICS]
    jenkins -->|imagem e chart| registry[(Registry OCI<br/>ou JFrog)]
    jenkins -->|um commit por etapa| config[Repositório de configuração]
    config --> argo[ArgoCD]
  end
  subgraph cluster [Kubernetes com Istio]
    gateway[Gateway · TLS] -->|75%| stable[API]
    gateway -->|25%| canary[API canário]
    stable & canary --> db[(PostgreSQL)]
    db -->|outbox| relay[Relay] -->|AMQP com TLS| mq{{RabbitMQ}} --> worker[Worker] --> db
  end
  registry --> argo --> cluster
  client([Cliente]) --> gateway
```

## Como rodar

Precisa de Docker com Compose e Bash (no Windows, Git Bash). As outras ferramentas rodam em contêiner.

```bash
./lab up        # o serviço, RabbitMQ, PostgreSQL e o agente do Datadog
./lab e2e       # comportamento, queda do RabbitMQ, telemetria e um backup restaurado para conferência
```

A API fica em <http://localhost:8088/docs>. A chave é `API_KEY` no arquivo `.env`, criado com valores aleatórios.

A plataforma completa precisa de cerca de 4 GB de memória livre, e mais 2 GB para o SonarQube:

```bash
./lab cluster   # Kubernetes, Istio, ArgoCD, um servidor Git e um registry
./lab sonar     # opcional, antes do Jenkins
./lab jenkins   # http://localhost:8085
./lab push      # envia seu último commit: o pipeline entrega como canário
./lab destroy   # remove tudo
```

`./lab` sem argumentos lista todos os comandos.

## O que tem aqui

| Área | O quê | Onde |
|---|---|---|
| Serviços | Python: API HTTP, relay do outbox e worker, em uma só imagem | [`app/`](app) |
| Contrato | OpenAPI 3.1 escrito primeiro; os testes falham se código e contrato divergirem | [`api/openapi.yaml`](api/openapi.yaml) |
| SQL | Migrações, restrições que impedem estados inválidos, relatório com window function, consultas de operação | [`db/`](db) |
| Mensageria | RabbitMQ com filas quorum, confirmação de publicação, fila de mensagens mortas e reenvio; só TLS, como no Amazon MQ | [`broker.py`](app/alfandega/broker.py) |
| Kubernetes | Chart Helm com esquema de valores; gateway Istio, mTLS obrigatório, tudo negado por padrão, canário por peso | [`deploy/chart`](deploy/chart) |
| GitOps | ArgoCD com app of apps, projeto restrito e chart vindo do registry | [`deploy/`](deploy) |
| CI/CD | Jenkins configurado como código, pipeline multibranch, biblioteca Groovy com testes unitários | [`Jenkinsfile`](Jenkinsfile), [`ci/`](ci) |
| Qualidade | Quality gate do SonarQube e Checkmarx KICS, que reprova em HIGH e CRITICAL | [`scripts/`](scripts) |
| AWS | Terraform: VPC, EKS, RDS, Amazon MQ, Secrets Manager, KMS, S3, papéis IAM por service account | [`infra/aws`](infra/aws) |
| Monitoramento | Métricas e logs JSON no Datadog, monitores em Terraform, cada um com runbook | [`infra/datadog`](infra/datadog), [`docs/runbooks.md`](docs/runbooks.md) |
| TLS | CA própria, certificados e verificação de validade em Bash | [`scripts/certs.sh`](scripts/certs.sh) |
| JFrog | Login, publicação e promoção entre repositórios, com conferência do digest | [`scripts/jfrog.py`](scripts/jfrog.py) |

## Como funciona uma entrega

1. Todo branch é testado e inspecionado. Só o `main` segue adiante.
2. O Jenkins publica a imagem e o chart com a mesma versão, por exemplo `1.0.4-ge0b8859`.
3. Ele faz o commit "canary at 0%" no repositório de configuração, e o ArgoCD aplica. Os testes chegam ao canário pelo
   cabeçalho `x-canary: always`, enquanto os clientes continuam na versão anterior.
4. Faz o commit "canary at 25%", envia 300 requisições e reprova se houver qualquer erro ou se a divisão não for mesmo 25%.
5. Faz o commit "promote", ou "abort" se alguma etapa falhou. O Jenkins não tem acesso ao cluster: o `git log` do
   repositório de configuração é o histórico de implantações.

## O que foi verificado e o que não foi

| | |
|---|---|
| **Roda de verdade, em um computador** | O serviço, RabbitMQ com TLS, políticas do Istio, ArgoCD, o pipeline do Jenkins com canário, promoção e cancelamento automático, SonarQube, KICS, backup e restauração |
| **Cliente real, servidor simulado** | O agente oficial do Datadog envia para o servidor de testes da própria Datadog. O Terraform aplica e destrói todos os recursos AWS no [moto](https://github.com/getmoto/moto), um emulador: isso prova que eles se encaixam, não que a AWS aceita cada valor |
| **Escrito, não executado** | JFrog (promoção testada contra um servidor substituto), Checkmarx One e os monitores do Datadog em conta real, porque exigem licença ou conta. Nada foi criado na AWS |

As evidências estão em [`docs/verification.md`](docs/verification.md), incluindo o que os testes encontraram.

[Decisões](docs/decisions.md) · [Runbooks](docs/runbooks.md) · [Verificação](docs/verification.md) · [Licença MIT](LICENSE)
