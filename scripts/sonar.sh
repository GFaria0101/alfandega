#!/usr/bin/env bash
# SonarQube analysis. Waits for the quality gate and fails if it does not pass.
# Needs SONAR_HOST_URL and SONAR_TOKEN. DOCKER_NETWORK is the network where the server is reachable.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SONAR_HOST_URL:?}" "${SONAR_TOKEN:?}"

name=alfandega-sonar-$$
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
export SONAR_HOST_URL SONAR_TOKEN
docker create --name "$name" --network "${DOCKER_NETWORK:-bridge}" -e SONAR_HOST_URL -e SONAR_TOKEN \
  -e SONAR_SCANNER_JAVA_OPTS=-Xmx384m sonarsource/sonar-scanner-cli:latest \
  -Dsonar.projectVersion="${VERSION:-dev}" >/dev/null
{ git ls-files -z; printf 'reports/coverage.xml\0'; } | tar --null -T - -cf - | docker cp - "$name:/usr/src/"
docker start -a "$name"
