{{- define "alfandega.labels" -}}
app.kubernetes.io/part-of: alfandega
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}

{{/* One workload. Arguments: root, name, component, track, tag, replicas, module, http, resources */}}
{{- define "alfandega.deployment" -}}
{{- $v := .root.Values -}}
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .name }}
  labels:
    {{- include "alfandega.labels" .root | nindent 4 }}
    app: {{ .component }}
spec:
  {{- if .replicas }}
  replicas: {{ .replicas }}
  {{- end }}
  revisionHistoryLimit: 3
  selector:
    matchLabels: {app: {{ .component }}, track: {{ .track }}}
  template:
    metadata:
      labels:
        app: {{ .component }}
        track: {{ .track }}
        version: {{ .tag | quote }}
        app.kubernetes.io/part-of: alfandega
        tags.datadoghq.com/env: {{ $v.env }}
        tags.datadoghq.com/service: alfandega-{{ .component }}
        tags.datadoghq.com/version: {{ .tag | quote }}
      annotations:
        ad.datadoghq.com/{{ .component }}.logs: '[{"source": "python", "service": "alfandega-{{ .component }}"}]'
    spec:
      serviceAccountName: alfandega-{{ .component }}
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        seccompProfile: {type: RuntimeDefault}
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: ScheduleAnyway
          labelSelector: {matchLabels: {app: {{ .component }}}}
      {{- if .http }}
      initContainers:
        - name: migrate
          {{- include "alfandega.container" . | nindent 10 }}
          command: [python, -m, alfandega.migrate]
      {{- end }}
      containers:
        - name: {{ .component }}
          {{- include "alfandega.container" . | nindent 10 }}
          command: [python, -m, {{ .module }}]
          {{- if .http }}
          ports: [{name: http, containerPort: 8000}]
          startupProbe: {httpGet: {path: /healthz, port: http}, periodSeconds: 2, failureThreshold: 30}
          livenessProbe: {httpGet: {path: /healthz, port: http}, periodSeconds: 10}
          readinessProbe: {httpGet: {path: /readyz, port: http}, periodSeconds: 5, timeoutSeconds: 4}
          # Lets the gateway stop sending requests before the process ends.
          lifecycle: {preStop: {sleep: {seconds: 5}}}
          {{- else }}
          livenessProbe:
            exec: {command: [python, -m, alfandega.healthcheck]}
            initialDelaySeconds: 20
            periodSeconds: 20
            timeoutSeconds: 5
          {{- end }}
      volumes:
        - name: tmp
          emptyDir: {sizeLimit: 16Mi}
        {{- with $v.caConfigMap }}
        - name: ca
          configMap: {name: {{ . }}}
        {{- end }}
{{- end }}

{{- define "alfandega.container" -}}
{{- $v := .root.Values -}}
image: "{{ $v.image.repository }}:{{ .tag }}"
imagePullPolicy: IfNotPresent
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: {drop: [ALL]}
resources: {{- toYaml .resources | nindent 2 }}
env:
  {{- range $name := list "DATABASE_URL" "AMQP_URL" "API_KEY" }}
  - name: {{ $name }}
    valueFrom: {secretKeyRef: {name: {{ $v.secretName }}, key: {{ $name }}}}
  {{- end }}
  - {name: DD_ENV, value: {{ $v.env }}}
  - {name: DD_SERVICE, value: alfandega-{{ .component }}}
  - {name: DD_VERSION, value: {{ .tag | quote }}}
  {{- if $v.datadog.enabled }}
  - name: DD_AGENT_HOST
    valueFrom: {fieldRef: {fieldPath: status.hostIP}}
  {{- end }}
  {{- if $v.caConfigMap }}
  - {name: CA_FILE, value: /tls/ca.crt}
  {{- end }}
volumeMounts:
  - {name: tmp, mountPath: /tmp}
  {{- if $v.caConfigMap }}
  - {name: ca, mountPath: /tls, readOnly: true}
  {{- end }}
{{- end }}
