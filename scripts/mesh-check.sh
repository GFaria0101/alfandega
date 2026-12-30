#!/usr/bin/env bash
# Proves that the mesh refuses what the policies say it refuses. Runs inside the tools image.
set -euo pipefail

try='import socket, ssl, sys
context = ssl.create_default_context(cafile="/tls/ca.crt")
try:
    raw = socket.create_connection((sys.argv[1], int(sys.argv[2])), 5)
    raw.settimeout(5)
    if sys.argv[3] == "tls":
        context.wrap_socket(raw, server_hostname=sys.argv[1])
    else:
        raw.sendall(b"\x00\x00\x00\x08\x04\xd2\x16\x2f")  # PostgreSQL SSLRequest: a server answers S or N
        assert raw.recv(1) in (b"S", b"N")
    print("open")
except (OSError, AssertionError):
    print("closed")'

expect() { # description, expected, actual
  if [[ $2 == "$3" ]]; then echo "ok  $1"; else echo "FAILED  $1: expected $2, got $3" >&2; exit 1; fi
}
from() { kubectl exec -n alfandega "deploy/$1" -c "$1" -- python -c "$try" "${@:2}"; }

expect "the worker reaches RabbitMQ over TLS" open "$(from worker rabbitmq 5671 tls)"
expect "the API cannot reach RabbitMQ" closed "$(from api rabbitmq 5671 tls)"
expect "the API reaches PostgreSQL" open "$(from api postgres 5432 postgres)"

image=$(kubectl get deploy api -n alfandega -o jsonpath='{.spec.template.spec.containers[0].image}')
outsider=$(kubectl run outsider-$$ -n default --image="$image" --restart=Never --rm -i --quiet --command -- \
  python -c 'import urllib.request
try:
    urllib.request.urlopen("http://api.alfandega/healthz", timeout=5)
    print("open")
except ConnectionResetError:
    print("closed")  # refused by the proxy; a wrong name or a stopped service would be another error
except OSError as error:
    print(repr(error))' 2>/dev/null)
expect "a pod outside the mesh cannot reach the API" closed "$outsider"
