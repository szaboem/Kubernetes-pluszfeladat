#!/usr/bin/env bash
# Deploys or upgrades the complete application with Helm - single command: ./deploy.sh
# The release is installed into the student's own namespace (Neptun code), as the
# assignment requires for every resource. Override with: NAMESPACE=... ./deploy.sh
set -euo pipefail

RELEASE="${RELEASE:-webapp}"
NAMESPACE="${NAMESPACE:-lp8dic}"
CHART_DIR="$(cd "$(dirname "$0")" && pwd)/helm/webapp"

# 1. Is Helm installed?
if ! command -v helm >/dev/null 2>&1; then
    echo "ERROR: helm is not installed (https://helm.sh/docs/intro/install/)" >&2
    exit 1
fi
echo "Helm: $(helm version --short)"

# 2-3. Install the chart if the release does not exist yet, otherwise upgrade it
if helm status "$RELEASE" --namespace "$NAMESPACE" >/dev/null 2>&1; then
    echo "Release '$RELEASE' exists in namespace '$NAMESPACE' -> helm upgrade"
    helm upgrade "$RELEASE" "$CHART_DIR" --namespace "$NAMESPACE" --wait --timeout 5m
else
    echo "Release '$RELEASE' not found in namespace '$NAMESPACE' -> helm install"
    helm install "$RELEASE" "$CHART_DIR" --namespace "$NAMESPACE" --create-namespace --wait --timeout 5m
fi

# 5. Status of the release
echo
helm status "$RELEASE" --namespace "$NAMESPACE"
