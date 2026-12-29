/**
 * Change the config repository, which ArgoCD follows. Jenkins never talks to the cluster.
 *
 *   gitops('canary', '1.0.7-gabc1234', '10')
 *   gitops('promote')
 */
def call(String action, String... arguments) {
    if (!(action in ['deploy', 'canary', 'promote', 'abort'])) {
        error "unknown release action: ${action}"
    }
    // Single quotes in the script and values in the environment: nothing is interpolated into the shell.
    withCredentials([usernamePassword(credentialsId: 'gitea', usernameVariable: 'GIT_USER', passwordVariable: 'GIT_PASSWORD')]) {
        withEnv(["RELEASE_STEP=${([action] + arguments.toList()).join(' ')}"]) {
            retry(3) {
                sh '''#!/bin/bash
                    set -euo pipefail
                    rm -rf .config
                    export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=credential.helper
                    export GIT_CONFIG_VALUE_0='!f() { echo "username=$GIT_USER"; echo "password=$GIT_PASSWORD"; }; f'
                    git clone --quiet --depth 1 "$CONFIG_REPOSITORY" .config
                    message=$(python3 scripts/release.py .config/apps/alfandega.yaml $RELEASE_STEP)
                    git -C .config -c user.name=jenkins -c user.email=jenkins@alfandega.test \
                        commit --quiet --all --message "$message" --message "Build: $BUILD_URL"
                    git -C .config push --quiet
                    echo "$message"
                '''
            }
        }
    }
}
