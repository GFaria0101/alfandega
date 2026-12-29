#!/usr/bin/env bash
# Checkmarx KICS: security scan of the Dockerfiles, Compose, Kubernetes, Helm, Terraform and OpenAPI files.
#
# In April 2026 malicious images were published in the official checkmarx/kics repository. So the image is pinned
# by digest, gets no network, and receives a copy of the tracked files instead of a mount of the working folder.
set -euo pipefail
cd "$(dirname "$0")/.."

image=checkmarx/kics:v2.2.3@sha256:3a4b37f6dc3e76b0169130e670f439f6d58e3a297734ff9ce1ceac5430634120
name=alfandega-kics-$$
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT

docker create --name "$name" --network none "$image" scan --ci --path /src --config /src/ci/kics.yaml >/dev/null
git ls-files -z | tar --null -T - --transform 's,^,src/,' -cf - | docker cp - "$name:/"
status=0
docker start -a "$name" || status=$?
mkdir -p reports
docker cp "$name:/tmp/results.json" reports/kics.json >/dev/null
jq -r '.queries[] | "\(.severity)\t\(.query_name)\t\(.files[] | "\(.file_name):\(.line)")"' reports/kics.json | sed 's,\.\./src/,,; s,/src/,,'
exit $status
