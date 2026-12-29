/** Publish the image and the chart with the same version. The registry may be JFrog or any other OCI registry. */
def image(String version) {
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
            helm push "reports/alfandega-$VERSION.tgz" "oci://$REGISTRY_PULL/charts" --ca-file "$CA_FILE"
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
