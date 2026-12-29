#!/usr/bin/env bash
# Private CA and server certificates for the lab.
#   certs.sh create [dir]         create what is missing or about to expire
#   certs.sh check  [dir] [days]  fail if a certificate is invalid or expires within <days>
set -euo pipefail

action=${1:-}
dir=${2:-.lab/tls}
days=${3:-14}

# name:DNS names
certificates=(
  "rabbitmq:rabbitmq,rabbitmq.alfandega.svc,rabbitmq.alfandega.svc.cluster.local,localhost"
  "gateway:alfandega.localhost"
  "registry:registry.alfandega.test,localhost"
)

valid_for() { openssl x509 -in "$1" -noout -checkend $(($2 * 86400)) >/dev/null 2>&1; }

# Files instead of <(...): the OpenSSL that ships with Git for Windows cannot read /dev/fd.
quietly() { "$@" 2>"$dir/openssl.log" || { cat "$dir/openssl.log" >&2; return 1; }; }

create_ca() {
  [[ -s $dir/ca.key ]] && valid_for "$dir/ca.crt" "$days" && return
  printf '%s\n' '[req]' 'distinguished_name=dn' 'x509_extensions=ext' 'prompt=no' \
    '[dn]' 'CN=Alfandega Lab CA' \
    '[ext]' 'basicConstraints=critical,CA:TRUE,pathlen:0' 'keyUsage=critical,keyCertSign,cRLSign' \
    'subjectKeyIdentifier=hash' >"$dir/openssl.cnf"
  quietly openssl req -x509 -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -sha256 -days 365 \
    -keyout "$dir/ca.key" -out "$dir/ca.crt" -config "$dir/openssl.cnf"
  rm -f "$dir"/{rabbitmq,gateway,registry}.crt
  echo "created CA"
}

create_certificate() {
  local name=$1 san="DNS:${2//,/,DNS:}"
  [[ -s $dir/$name.key ]] && valid_for "$dir/$name.crt" "$days" && return
  printf '%s\n' '[req]' 'distinguished_name=dn' 'prompt=no' '[dn]' "CN=${2%%,*}" >"$dir/openssl.cnf"
  quietly openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
    -keyout "$dir/$name.key" -out "$dir/$name.csr" -config "$dir/openssl.cnf"
  printf '%s\n' 'basicConstraints=critical,CA:FALSE' 'keyUsage=critical,digitalSignature' \
    'extendedKeyUsage=serverAuth' "subjectAltName=$san" 'authorityKeyIdentifier=keyid' >"$dir/openssl.cnf"
  quietly openssl x509 -req -in "$dir/$name.csr" -CA "$dir/ca.crt" -CAkey "$dir/ca.key" -CAcreateserial \
    -sha256 -days 90 -out "$dir/$name.crt" -extfile "$dir/openssl.cnf"
  rm "$dir/$name.csr"
  # The containers read the key as other users.
  chmod 644 "$dir/$name.key"
  echo "created $name"
}

case $action in
  create)
    mkdir -p "$dir"
    create_ca
    for entry in "${certificates[@]}"; do create_certificate "${entry%%:*}" "${entry#*:}"; done
    rm -f "$dir/openssl.cnf" "$dir/openssl.log"
    ;;
  check)
    status=0
    for entry in "${certificates[@]}"; do
      name=${entry%%:*}
      if ! openssl verify -CAfile "$dir/ca.crt" "$dir/$name.crt" >/dev/null 2>&1; then
        echo "INVALID   $name"
        status=1
      elif ! valid_for "$dir/$name.crt" "$days"; then
        echo "EXPIRING  $name ($(openssl x509 -in "$dir/$name.crt" -noout -enddate))"
        status=1
      else
        echo "OK        $name ($(openssl x509 -in "$dir/$name.crt" -noout -enddate))"
      fi
    done
    exit $status
    ;;
  *)
    sed -n '2,4p' "$0" >&2
    exit 2
    ;;
esac
