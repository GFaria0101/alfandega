# alfandega-config

What runs in the cluster. The pipeline changes `apps/alfandega.yaml` with one commit per release step, so
`git log` is the deployment history. To roll back: `./lab deploy <previous version>`. This folder is the initial content of the repository.
