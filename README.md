# Memory Palace

Memory Palace is a private Flask archive for people and moments. Its mobile-first interface follows the supplied Figma design: a starfield, constellation dashboard, timeline, vault, search, and two-sided memory cards.

## Product scope

- Register, sign in, sign out, and recover a forgotten password through Supabase Auth.
- Create, browse, search, edit, and delete personal memory cards.
- Store portrait and symbolic-art images in a private Supabase Storage bucket.
- Enforce user ownership in Supabase Postgres Row Level Security and Storage policies.
- Run locally, deploy to Azure App Service for the assignment, and remain compatible with Vercel Functions.

The app never uses a Supabase service-role key. The server calls Supabase APIs with a publishable key and the signed-in user's access token. Keep user memories private; do not create a public example account. When a new account has no saved cards, the dashboard and vault show two read-only examples rendered from bundled images; these examples are never inserted into Supabase.

## Project structure

```text
.
├── app.py
├── services/supabase_api.py
├── requirements.txt
├── requirements-dev.txt
├── templates/                  Flask/Jinja screens
├── public/static/              Local CSS, JS, icons, and Figma images
├── supabase/migrations/        Table, RLS, bucket, and Storage policies
├── tests/                      Automated unit and route tests
├── Dockerfile
├── Jenkinsfile
├── scripts/configure_azure_container.sh
├── .github/workflows/deploy.yml
└── vercel.json
```

## Configure Supabase

1. In your Supabase project, open **SQL Editor** and run `supabase/migrations/202612120001_memory_palace.sql`.
2. In **Authentication → URL Configuration**, set the Site URL to your current app base URL and allow the matching recovery callback, `/auth/recovery`. Add localhost for local development and each deployed host when ready.
3. In **Authentication → Email Templates → Reset Password**, link directly to the allow-listed app callback and include the one-time token hash, for example: `{{ .RedirectTo }}?token_hash={{ .TokenHash }}&type=recovery`. Do not put project secrets in the template.
4. Copy `.env.example` to `.env`. Fill `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` from the project Connect panel. Generate a long random `SECRET_KEY`, set `PUBLIC_BASE_URL=http://127.0.0.1:5000`, and use `COOKIE_SECURE=false` only for local HTTP development.

The SQL creates the card table, user-scoped RLS policies, a private `memory-images` bucket, and user-folder policies. The app resizes and re-encodes uploads to WebP before storing them. Signed image URLs expire after five minutes.

## Run on Windows

In Visual Studio Code, open the project folder and use **Terminal → New Terminal**:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env` with your local Supabase URL and publishable key. Then run:

```powershell
python app.py
```

Open `http://127.0.0.1:5000`. To run the automated tests:

```powershell
pytest -q
```

The tests mock Supabase and do not create users, cards, or images in a real project. To use the app locally, you need a Supabase project with the migration applied and email auth configured.

## Assignment deployment: Docker, Jenkins, GitHub Actions, and Azure

The assignment requires both independent pipelines to deploy the same application to the same Azure App Service. The Jenkinsfile and GitHub Actions workflow build from this Dockerfile and publish tagged images to Docker Hub.

### Build and run locally

Use Docker Desktop or a Docker Engine host:

```sh
docker build -t memory-palace:local .
docker run --rm --name memory-palace -p 8000:8000 --env-file .env memory-palace:local
docker logs memory-palace
docker stop memory-palace
```

The container listens on port 8000. Create the local `.env` from `.env.example` and supply the same Supabase URL, publishable key, Flask secret, secure-cookie setting, and public base URL as a local run.

### GitHub Actions

The workflow runs tests and validates a Docker build for pull requests and pushes. A push to `main` also publishes the image to Docker Hub, configures the existing Azure App Service to pull that tag, restarts it, and checks `/healthz`.

In **Settings → Secrets and variables → Actions**, add these repository variables:

| Variable | Value |
| --- | --- |
| `AZURE_WEBAPP_NAME` | `mp-saad-0824` |
| `AZURE_RESOURCE_GROUP` | `rg-memory-palace-lab` |
| `AZURE_WEBAPP_URL` | Full public app URL, including the Azure regional suffix, without a trailing slash |
| `DOCKERHUB_REPOSITORY` | Your lowercase Docker Hub namespace and image name, such as `yourname/memory-palace` |

Add these repository secrets:

| Secret | Value |
| --- | --- |
| `AZURE_CREDENTIALS` | The service-principal JSON generated for the web app |
| `DOCKERHUB_USERNAME` | Docker Hub username |
| `DOCKERHUB_TOKEN` | Docker Hub access token with push access to the repository |

The Docker Hub repository can be private; the pipeline also configures App Service registry credentials so Azure can pull the image.

### Jenkins

Set up Jenkins on a VM or with Docker and connect a Linux agent that has Docker Engine and CLI, Python 3.12, Azure CLI, and curl. Create a Pipeline or Multibranch Pipeline job that loads the repository's `Jenkinsfile`. Configure a GitHub webhook so pushes and pull requests trigger it. See [jenkins-setup.md](jenkins-setup.md) for credential IDs and the agent setup.

Create Jenkins credentials `dockerhub-credentials`, `azure-client-id`, `azure-client-secret`, `azure-tenant-id`, and `azure-subscription-id`. Set the Docker Hub repository, Azure App Service name/resource group, and full public Azure URL in the Jenkinsfile. Feature branches run tests and build the image; `main` additionally publishes, deploys, and checks the live health endpoint.

### Azure App Service

Keep the existing App Service in the Central India region. In **Configuration → General settings**, select the Linux custom container stack. Set `WEBSITES_PORT=8000` in **Environment variables → App settings**. Preserve the existing `SECRET_KEY`, `COOKIE_SECURE`, `PUBLIC_BASE_URL`, `SUPABASE_URL`, and `SUPABASE_PUBLISHABLE_KEY` settings. The container listens on port 8000 and serves the health route at `/healthz`.

A Linux custom container is supported by the F1 plan, according to Microsoft's App Service container quickstart. The F1 tier has shared-resource limits; if the portal or subscription does not allow switching this existing app to a custom image, a supported Linux plan will be needed. Confirm any upgrade cost before changing the plan. Azure's custom container guide uses `WEBSITES_PORT` to map the app's listening port. See [Microsoft's custom container guide](https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container) and [Linux container quickstart](https://learn.microsoft.com/en-us/azure/app-service/containers/quickstart-docker-go).

The two pipelines are separate deployment routes. Each publishes its commit-tagged image to Docker Hub and configures the same App Service to pull that image. The current Flask code deployment workflow has been replaced by the container workflow. On its first successful main-branch deployment, the pipeline switches the existing Linux App Service from the Python code stack to a Linux custom container, points it at the Docker Hub image, sets `WEBSITES_PORT=8000`, and restarts it. The switch needs a published image and the configured Azure and Docker Hub credentials; it does not happen when the feature branch is merely opened as a pull request.

## Planned deployment: Vercel

The root `app.py` exports a top-level Flask `app`, `.python-version` pins Python 3.12, `public/static/` holds static files, and `vercel.json` includes the Jinja templates in the function bundle. Import the same GitHub repository into Vercel, then set the same app secrets as environment variables for the intended environments. Set `PUBLIC_BASE_URL` to the Vercel deployment domain and add `/auth/recovery` to Supabase's redirect allow list.

The app does not write to local disk for durable state. Upload requests are capped below the documented Vercel function body limit. Vercel's Python/Flask runtime is currently documented as Beta, so confirm its current availability and limits before connecting the production domain. See [Vercel's Flask guide](https://vercel.com/kb/guide/ship-a-flask-app-on-vercel) and [Python runtime documentation](https://vercel.com/docs/functions/runtimes/python).

## Security notes

- Never commit `.env`, GitHub credentials, Supabase service-role keys, access/refresh tokens, test passwords, or real personal memories.
- Do not disable RLS or make the image bucket public to fix an authorization error.
- The Flask session contains only short-lived UI state and CSRF token. Supabase access and refresh tokens use HTTP-only cookies; set `COOKIE_SECURE=true` on HTTPS hosts.
- Each database or image request is authorized with the user's access token. Do not add a server-side service-role fallback.
- For real account use, configure email confirmation and recovery links for each deployed hostname in Supabase Auth settings.

