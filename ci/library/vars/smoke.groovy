/**
 * Run scripts/e2e.py through the gateway, as a client would.
 *
 *   smoke(['version', '1.0.7-gabc1234'], true)   // true: send the requests to the canary
 */
def call(List<String> arguments, boolean canary = false) {
    withCredentials([string(credentialsId: 'api-key', variable: 'API_KEY')]) {
        withEnv(["E2E=${arguments.join(' ')}", "EXTRA_HEADER=${canary ? 'x-canary: always' : ''}"]) {
            sh '''
                gateway=$(getent ahostsv4 "$GATEWAY_NODE" | awk '{ print $1; exit }')
                docker build --quiet --target test --tag alfandega-e2e:ci . >/dev/null
                name=alfandega-e2e-$$
                trap 'docker rm -f $name >/dev/null' EXIT
                docker create --name $name --network kind --add-host "alfandega.localhost:$gateway" \
                    -e BASE_URL=https://alfandega.localhost:30443 -e CA_FILE=/srv/ca.crt -e API_KEY -e EXTRA_HEADER \
                    alfandega-e2e:ci python scripts/e2e.py $E2E >/dev/null
                docker cp --quiet "$CA_FILE" $name:/srv/ca.crt
                docker start -a $name
            '''
        }
    }
}
