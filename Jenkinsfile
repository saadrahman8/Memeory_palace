pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    environment {
        AZURE_WEBAPP_NAME = 'mp-saad-0824'
        AZURE_RESOURCE_GROUP = 'rg-memory-palace-lab'
        AZURE_WEBAPP_URL = 'https://mp-saad-0824-d8gzbyg3d5b3c5fr.centralindia-01.azurewebsites.net'
        DOCKERHUB_REPOSITORY = 'REPLACE_WITH_DOCKERHUB_USERNAME/memory-palace'
        IMAGE_TAG = 'unset'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script { env.IMAGE_TAG = sh(returnStdout: true, script: 'git rev-parse --short=12 HEAD').trim() }
            }
        }

        stage('Install dependencies') {
            steps {
                sh 'python3.12 -m pip install --user -r requirements-dev.txt'
            }
        }

        stage('Test') {
            steps {
                sh 'python3.12 -m pytest -q'
            }
        }

        stage('Build Docker image') {
            steps {
                sh 'docker build --tag "$DOCKERHUB_REPOSITORY:$IMAGE_TAG" .'
            }
        }

        stage('Publish image to Docker Hub') {
            when { branch 'main' }
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-credentials',
                    usernameVariable: 'DOCKERHUB_USERNAME',
                    passwordVariable: 'DOCKERHUB_TOKEN'
                )]) {
                    sh '''
                        printf '%s' "$DOCKERHUB_TOKEN" | docker login --username "$DOCKERHUB_USERNAME" --password-stdin
                        docker push "$DOCKERHUB_REPOSITORY:$IMAGE_TAG"
                        docker logout
                    '''
                }
            }
        }

        stage('Deploy container to Azure') {
            when { branch 'main' }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'dockerhub-credentials',
                        usernameVariable: 'DOCKERHUB_USERNAME',
                        passwordVariable: 'DOCKERHUB_TOKEN'
                    ),
                    string(credentialsId: 'azure-client-id', variable: 'AZURE_CLIENT_ID'),
                    string(credentialsId: 'azure-client-secret', variable: 'AZURE_CLIENT_SECRET'),
                    string(credentialsId: 'azure-tenant-id', variable: 'AZURE_TENANT_ID'),
                    string(credentialsId: 'azure-subscription-id', variable: 'AZURE_SUBSCRIPTION_ID')
                ]) {
                    sh '''
                        az login --service-principal \
                          --username "$AZURE_CLIENT_ID" \
                          --password "$AZURE_CLIENT_SECRET" \
                          --tenant "$AZURE_TENANT_ID" --output none
                        az account set --subscription "$AZURE_SUBSCRIPTION_ID"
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
                          --settings WEBSITES_PORT=8000 --output none
                        az webapp restart --resource-group "$AZURE_RESOURCE_GROUP" --name "$AZURE_WEBAPP_NAME"
                    '''
                }
            }
        }

        stage('Verify deployment') {
            when { branch 'main' }
            steps {
                sh '''
                    for attempt in $(seq 1 24); do
                      if curl --fail --silent --show-error "$AZURE_WEBAPP_URL/healthz"; then
                        exit 0
                      fi
                      sleep 10
                    done
                    echo "The deployed app did not pass its health check."
                    exit 1
                '''
            }
        }
    }

    post {
        always {
            sh 'docker logout || true'
            sh 'az logout || true'
        }
    }
}
