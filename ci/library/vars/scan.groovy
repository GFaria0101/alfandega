/** Quality and security gates. Each one stops the pipeline when it does not pass. */
def sonarqube(String version) {
    if (!env.SONAR_HOST_URL) {
        unstable 'SONAR_HOST_URL is not set: SonarQube did not run'
        return
    }
    withCredentials([string(credentialsId: 'sonarqube', variable: 'SONAR_TOKEN')]) {
        withEnv(["VERSION=${version}"]) {
            sh 'scripts/sonar.sh'
        }
    }
}

def kics() {
    sh 'scripts/kics.sh'
}

/** Checkmarx One needs a commercial licence, so this gate only runs where one is configured. */
def checkmarx() {
    if (!env.CX_BASE_URI) {
        echo 'CX_BASE_URI is not set: Checkmarx One (SAST and SCA) skipped, KICS covers the infrastructure code'
        return
    }
    withCredentials([string(credentialsId: 'checkmarx', variable: 'CX_APIKEY')]) {
        sh '''
            cx scan create --project-name alfandega --branch "$BRANCH_NAME" --file-source . \
                --scan-types sast,sca --threshold "sast-critical=1;sast-high=1;sca-critical=1" --output-path reports
        '''
    }
}
