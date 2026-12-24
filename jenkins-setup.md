# Jenkins setup

Run Jenkins on a VM or in Docker. The Jenkins controller schedules the job; an agent runs its steps. Use a Linux agent with Docker Engine and Docker CLI, Python 3.12, pip, Azure CLI, and curl installed. The agent must be able to build and run Docker images.

Create a Multibranch Pipeline job (a plain Pipeline job skips the publish and deploy stages, which use `when { branch 'main' }`) that points to this repository and uses the checked-in `Jenkinsfile`. Configure a GitHub webhook to trigger builds when branches are pushed and pull requests are opened or updated. Install the Pipeline, Git, Credentials Binding, and Docker Pipeline plugins if they are not already present. A Freestyle job is configured through UI build steps; this project uses a Pipeline because its stages are versioned as code in the repository.

Create these Jenkins credentials without putting their values in source control:

- `dockerhub-credentials`: Username with password/token. The token needs permission to push the selected Docker Hub repository.
- `azure-client-id`, `azure-client-secret`, `azure-tenant-id`, `azure-subscription-id`: Secret text credentials for an Azure service principal that can update the target App Service.

Set `DOCKERHUB_REPOSITORY` in the Jenkinsfile to the lowercase Docker Hub namespace and repository, for example `yourname/memory-palace`. Review the Azure app name, resource group, Docker Hub repository, and full public Azure URL constants in the Jenkinsfile before the first run.

The pipeline checks out the code, installs dependencies, runs pytest, builds the image, publishes on `main`, configures the App Service to pull that same image, restarts the app, and checks `/healthz`. Non-main branches run checkout, install, test, and image build only.

For the Azure container deployment, the App Service must be configured for a Linux custom container, with `WEBSITES_PORT=8000`. Preserve the existing Supabase and Flask settings when adding this setting.
