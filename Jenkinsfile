@Library('alfandega') _

import lab.Version

pipeline {
    agent any
    options {
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
        timestamps()
    }
    environment {
        // Set in ci/casc.yaml: REGISTRY_PUSH, REGISTRY_PULL, CONFIG_REPOSITORY, GATEWAY_NODE, CA_FILE, SONAR_HOST_URL
        VERSION = "${Version.of('1.0', env.BUILD_NUMBER, env.GIT_COMMIT)}"
    }
    stages {
        stage('Verify') {
            parallel {
                stage('Tests') {
                    steps { sh 'scripts/ci-test.sh' }
                    post { always { junit testResults: 'reports/junit.xml', allowEmptyResults: true } }
                }
                stage('Infrastructure code') {
                    steps { sh 'scripts/lint-infra.sh' }
                }
            }
        }
        stage('Inspect') {
            stages {
                stage('SonarQube') { steps { script { scan.sonarqube(env.VERSION) } } }
                stage('Checkmarx') { steps { script { scan.kics(); scan.checkmarx() } } }
            }
        }
        stage('Publish') {
            when { branch pattern: 'main|origin/main', comparator: 'REGEXP' }
            steps { script { publish.image(env.VERSION); publish.chart(env.VERSION) } }
        }
        stage('Canary') {
            when { branch pattern: 'main|origin/main', comparator: 'REGEXP' }
            steps {
                script {
                    try {
                        // No traffic yet: only requests that ask for the canary reach it.
                        gitops('canary', env.VERSION, '0')
                        smoke(['version', env.VERSION], true)
                        smoke(['flow'], true)
                        gitops('canary', env.VERSION, '25')
                        smoke(['share', env.VERSION])
                    } catch (failure) {
                        gitops('abort')
                        throw failure
                    }
                }
            }
        }
        stage('Promote') {
            when { branch pattern: 'main|origin/main', comparator: 'REGEXP' }
            steps {
                script {
                    publish.promote(env.VERSION)
                    gitops('promote')
                    smoke(['version', env.VERSION])
                    smoke(['flow'])
                }
            }
        }
    }
    post {
        always { archiveArtifacts artifacts: 'reports/*', allowEmptyArchive: true }
        cleanup { cleanWs() }
    }
}
