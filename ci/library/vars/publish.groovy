/** Publish the image and the chart with the same version. The registry may be JFrog or any other OCI registry. */
def image(String version) {
    login()
    withEnv(["VERSION=${version}"]) {
        sh '''
            docker build --quiet --target runtime --build-arg "VERSION=$VERSION" --tag "$REGISTRY_PUSH/alfandega:$VERSION" .
            docker push --quiet "$REGISTRY_PUSH/alfandega:$VERSION"
        '''
    }
}

def chart(String version) {
    withEnv(["VERSION=${version}"]) {
        sh '''
            helm package deploy/chart --version "$VERSION" --app-version "$VERSION" --destination reports
            helm push "reports/alfandega-$VERSION.tgz" "oci://$REGISTRY_PULL/charts" ${REGISTRY_CA_FILE:+--ca-file "$REGISTRY_CA_FILE"}
        '''
    }
}

/** The registry of the lab has no users. JFrog does, and Helm reads the same login. */
private login() {
    if (!env.JFROG_URL) {
        return
    }
    withCredentials([string(credentialsId: 'jfrog', variable: 'JFROG_TOKEN')]) {
        sh '''
            for registry in "${REGISTRY_PUSH%%/*}" "${REGISTRY_PULL%%/*}"; do
                printf %s "$JFROG_TOKEN" | docker login --username "$JFROG_USER" --password-stdin "$registry"
            done
        '''
    }
}

/** JFrog only: copy the tested image to the production repository, without building it again. */
def promote(String version) {
    if (!env.JFROG_URL) {
        echo 'JFROG_URL is not set: the registry has a single repository, nothing to promote'
        return
    }
    withCredentials([string(credentialsId: 'jfrog', variable: 'JFROG_TOKEN')]) {
        withEnv(["VERSION=${version}"]) {
            sh 'python3 scripts/jfrog.py promote alfandega "$VERSION" docker-dev-local docker-prod-local'
        }
    }
}
