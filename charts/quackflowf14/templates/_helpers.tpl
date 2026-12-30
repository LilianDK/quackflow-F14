{{- define "quackflow.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{/* Labels für eine Komponente: include "quackflow.selectorLabels" (list . "app") */}}
{{- define "quackflow.selectorLabels" -}}
{{- $ctx := index . 0 -}}
app.kubernetes.io/name: {{ $ctx.Chart.Name }}
app.kubernetes.io/instance: {{ $ctx.Release.Name }}
app.kubernetes.io/component: {{ index . 1 }}
{{- end -}}

{{- define "quackflow.labels" -}}
{{- $ctx := index . 0 -}}
{{ include "quackflow.selectorLabels" . }}
app.kubernetes.io/version: {{ $ctx.Values.image.tag | quote }}
app.kubernetes.io/managed-by: {{ $ctx.Release.Service }}
helm.sh/chart: {{ printf "%s-%s" $ctx.Chart.Name $ctx.Chart.Version }}
{{- end -}}

{{/* Sicherheitseinstellungen für alle Container. Das Image bringt den Benutzer 65532 mit, läuft aber auch mit jedem
     anderen. 10001 bleibt, weil die Dateien im bestehenden Datenspeicher diesem Benutzer gehören. */}}
{{- define "quackflow.podSecurity" -}}
runAsNonRoot: true
runAsUser: 10001
runAsGroup: 10001
fsGroup: 10001
seccompProfile:
  type: RuntimeDefault
{{- end -}}

{{- define "quackflow.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities: { drop: ["ALL"] }
{{- end -}}
