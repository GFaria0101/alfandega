# Every command-line tool the project needs, pinned. "tools" is used by ./lab, "jenkins" by the CI server.
FROM alpine:3.24 AS download
ARG TARGETARCH=amd64 HELM=v4.3.3 KIND=v0.33.0 KUBECTL=v1.36.1 KUBECONFORM=v0.8.0 TERRAFORM=1.17.3 ISTIO=1.32.2
RUN apk add --no-cache curl unzip
WORKDIR /out
# Each download is checked against the checksum its project publishes.
RUN set -eux; get() { curl -fsSL --retry 5 -o "$2" "$1"; }; \
    get "https://get.helm.sh/helm-$HELM-linux-$TARGETARCH.tar.gz" /tmp/helm.tgz; \
    get "https://get.helm.sh/helm-$HELM-linux-$TARGETARCH.tar.gz.sha256sum" /tmp/helm.sum; \
    echo "$(cut -d' ' -f1 /tmp/helm.sum)  /tmp/helm.tgz" | sha256sum -c; \
    tar -xzf /tmp/helm.tgz --strip-components=1 "linux-$TARGETARCH/helm"; \
    get "https://github.com/kubernetes-sigs/kind/releases/download/$KIND/kind-linux-$TARGETARCH" kind; \
    get "https://github.com/kubernetes-sigs/kind/releases/download/$KIND/kind-linux-$TARGETARCH.sha256sum" /tmp/kind.sum; \
    echo "$(cut -d' ' -f1 /tmp/kind.sum)  kind" | sha256sum -c; \
    get "https://dl.k8s.io/release/$KUBECTL/bin/linux/$TARGETARCH/kubectl" kubectl; \
    get "https://dl.k8s.io/release/$KUBECTL/bin/linux/$TARGETARCH/kubectl.sha256" /tmp/kubectl.sum; \
    echo "$(cat /tmp/kubectl.sum)  kubectl" | sha256sum -c; \
    cd /tmp; \
    get "https://github.com/yannh/kubeconform/releases/download/$KUBECONFORM/kubeconform-linux-$TARGETARCH.tar.gz" "kubeconform-linux-$TARGETARCH.tar.gz"; \
    get "https://github.com/yannh/kubeconform/releases/download/$KUBECONFORM/CHECKSUMS" kubeconform.sum; \
    grep "kubeconform-linux-$TARGETARCH.tar.gz" kubeconform.sum | sha256sum -c; \
    tar -xzf "kubeconform-linux-$TARGETARCH.tar.gz" -C /out kubeconform; \
    get "https://releases.hashicorp.com/terraform/$TERRAFORM/terraform_${TERRAFORM}_linux_$TARGETARCH.zip" "terraform_${TERRAFORM}_linux_$TARGETARCH.zip"; \
    get "https://releases.hashicorp.com/terraform/$TERRAFORM/terraform_${TERRAFORM}_SHA256SUMS" terraform.sum; \
    grep "_linux_$TARGETARCH.zip" terraform.sum | sha256sum -c; \
    unzip -q "terraform_${TERRAFORM}_linux_$TARGETARCH.zip" terraform -d /out; \
    get "https://github.com/istio/istio/releases/download/$ISTIO/istio-$ISTIO-linux-$TARGETARCH.tar.gz" "istio-$ISTIO-linux-$TARGETARCH.tar.gz"; \
    get "https://github.com/istio/istio/releases/download/$ISTIO/istio-$ISTIO-linux-$TARGETARCH.tar.gz.sha256" istio.sum; \
    sha256sum -c istio.sum; \
    tar -xzf "istio-$ISTIO-linux-$TARGETARCH.tar.gz" -C /tmp; \
    mv "istio-$ISTIO/bin/istioctl" /out/; \
    mv "istio-$ISTIO/manifests/charts" /charts; \
    chmod 755 /out/*

FROM docker:29-cli AS docker

FROM python:3.13-slim AS tools
RUN apt-get update && apt-get install -y --no-install-recommends curl git jq openssl shellcheck && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --root-user-action=ignore PyYAML==6.0.5
COPY --from=docker /usr/local/bin/docker /usr/local/bin/
COPY --from=docker /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins
COPY --from=download /out/ /usr/local/bin/
# The public Istio chart repository answers 403 since its Google Cloud project was deleted. The release has the same charts.
COPY --from=download /charts /opt/istio
# On Linux the mounted repository belongs to the user of the host, not to root, and Git refuses it.
RUN git config --system --add safe.directory /work
WORKDIR /work

FROM jenkins/jenkins:lts-jdk21 AS jenkins
# kics-scan ignore-line
USER root
RUN apt-get update && apt-get install -y --no-install-recommends jq python3 python3-yaml shellcheck && rm -rf /var/lib/apt/lists/*
COPY --from=docker /usr/local/bin/docker /usr/local/bin/
COPY --from=docker /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins
COPY --from=download /out/ /usr/local/bin/
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY casc.yaml /usr/share/jenkins/casc.yaml
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/casc.yaml JAVA_OPTS="-Djenkins.install.runSetupWizard=false -Xmx512m"
# Stays root to reach the Docker socket. That socket is root on the host anyway: use this image only in the lab.
