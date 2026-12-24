#!/usr/bin/env bash
set -euo pipefail

: "${AZURE_RESOURCE_GROUP:?Set the Azure resource group name}"
: "${AZURE_WEBAPP_NAME:?Set the Azure App Service name}"
: "${DOCKERHUB_REPOSITORY:?Set the Docker Hub namespace and repository}"
: "${IMAGE_TAG:?Set the Docker image tag}"
: "${DOCKERHUB_USERNAME:?Set the Docker Hub username}"
: "${DOCKERHUB_TOKEN:?Set the Docker Hub access token}"

az webapp config container set \
  --resource-group "$AZURE_RESOURCE_GROUP" \
  --name "$AZURE_WEBAPP_NAME" \
  --container-image-name "$DOCKERHUB_REPOSITORY:$IMAGE_TAG" \
  --container-registry-url https://index.docker.io \
  --container-registry-user "$DOCKERHUB_USERNAME" \
  --container-registry-password "$DOCKERHUB_TOKEN"

az webapp config appsettings set \
  --resource-group "$AZURE_RESOURCE_GROUP" \
  --name "$AZURE_WEBAPP_NAME" \
  --settings WEBSITES_PORT=8000

az webapp restart \
  --resource-group "$AZURE_RESOURCE_GROUP" \
  --name "$AZURE_WEBAPP_NAME"
