#!/usr/bin/env bash
# Checkmarx KICS: security scan of the Dockerfiles, Compose, Kubernetes, Helm, Terraform and OpenAPI files.
#
# In April 2026 malicious images were published in the official checkmarx/kics repository. So the image is pinned
# by digest, gets no network, and receives a copy of the tracked files instead of a mount of the working folder.
# Needs docker, git, helm and jq: run it with ./lab kics.
set -euo pipefail
cd "$(dirname "$0")/.."

image=checkmarx/kics:v2.2.3@sha256:3a4b37f6dc3e76b0169130e670f439f6d58e3a297734ff9ce1ceac5430634120
name=alfandega-kics-$$
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

docker create --name "$name" --network none "$image" scan --ci --path /src --config /src/ci/kics.yaml >/dev/null
# Templates are not YAML until they are rendered, so the scan gets the result.
rendered=$(mktemp -d)
helm template alfandega deploy/chart --namespace alfandega --set image.tag=1.0.0 >"$rendered/chart.yaml"
tar -C "$rendered" --transform 's,^\.,src/rendered,' -cf - ./chart.yaml | docker cp - "$name:/"
git ls-files -z -- ':!deploy/chart' | tar --null -T - --transform 's,^,src/,' -cf - | docker cp - "$name:/"
status=0
docker start -a "$name" || status=$?
mkdir -p reports
docker cp "$name:/tmp/results.json" reports/kics.json >/dev/null
# The complete list, with LOW and INFO, is in reports/kics.json.
jq -r '.queries[] | select(.severity | IN("CRITICAL", "HIGH", "MEDIUM")) | "\(.severity)\t\(.query_name)\t\(.files[] | "\(.file_name):\(.line)")"' reports/kics.json | sed 's,\.\./src/,,; s,/src/,,'
exit $status
