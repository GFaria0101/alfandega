#!/usr/bin/env bash
# Static checks of everything that is not Python. Needs the tools of ci/tools.Dockerfile.
set -euo pipefail
cd "$(dirname "$0")/.."

schemas=(
  -schema-location default
  -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'
)

echo "== shell"
shellcheck --severity=warning lab scripts/*.sh
echo "== chart"
helm lint --quiet deploy/chart --set-string image.tag=0.0.0
for options in "" ",canary.enabled=true,canary.tag=1.0.1,canary.weight=25,api.autoscaling.enabled=true,datadog.enabled=true"; do
  helm template alfandega deploy/chart --namespace alfandega --set "image.tag=1.0.0$options" |
    kubeconform -strict -summary "${schemas[@]}"
done
helm template alfandega deploy/chart --namespace alfandega -f deploy/values-aws.yaml --set image.tag=1.0.0 |
  kubeconform -strict -summary "${schemas[@]}"
if helm template alfandega deploy/chart --set image.tag=latest >/dev/null 2>&1; then
  echo "the chart must refuse the tag latest" >&2
  exit 1
fi
echo "== manifests"
kubeconform -strict -summary -ignore-filename-pattern kustomization "${schemas[@]}" deploy/deps deploy/lab/project.yaml deploy/config/apps
echo "== terraform"
for module in infra/*/; do
  terraform fmt -check -diff "$module"
  export TF_DATA_DIR=/tmp/terraform-${module//\//-} TF_PLUGIN_CACHE_DIR=/tmp/terraform-cache
  mkdir -p "$TF_PLUGIN_CACHE_DIR"
  terraform -chdir="$module" init -backend=false -input=false >/dev/null
  terraform -chdir="$module" validate
  terraform -chdir="$module" test
done
