# Memory Palace

Memory Palace is a private Flask archive for people and moments. Its mobile-first interface follows the supplied Figma design: a starfield, constellation dashboard, timeline, vault, search, and two-sided memory cards.

## Product scope

- Register, sign in, sign out, and recover a forgotten password through Supabase Auth.
- Create, browse, search, edit, and delete personal memory cards.
- Store portrait and symbolic-art images in a private Supabase Storage bucket.
- Enforce user ownership in Supabase Postgres Row Level Security and Storage policies.
- Run locally, deploy to Azure App Service for the assignment, and remain compatible with Vercel Functions.

The app never uses a Supabase service-role key. The server calls Supabase APIs with a publishable key and the signed-in user's access token. Keep user memories private; do not create a public example account.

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

## Assignment deployment: Azure App Service

The primary target remains the assignment's Linux App Service and GitHub Actions CI/CD pipeline.

1. Create a **Code** Web App on **Linux** with **Python 3.12**, in the student subscription and a plan whose cost/credit impact you have reviewed.
2. Set the Startup Command to:

   ```text
   gunicorn --bind=0.0.0.0 --timeout 600 app:app
   ```

3. Add these App Service application settings:

   | Setting | Value |
   | --- | --- |
   | `SCM_DO_BUILD_DURING_DEPLOYMENT` | `true` |
   | `SECRET_KEY` | A long random value, private |
   | `COOKIE_SECURE` | `true` |
   | `PUBLIC_BASE_URL` | `https://<your-app>.azurewebsites.net` |
   | `SUPABASE_URL` | Your Supabase Project URL |
   | `SUPABASE_PUBLISHABLE_KEY` | Your Supabase publishable key |

4. In GitHub repository Actions settings, add variable `AZURE_WEBAPP_NAME` and secret `AZURE_CREDENTIALS`. The workflow runs the mocked-Supabase tests before deploying pushes to `main` using the assignment's service-principal secret method. Scope Website Contributor to this Web App. OIDC is documented as an alternative in the lab guide.
   Until both settings exist, test steps run and Azure login/deploy are skipped. Once configured, each push to `main` runs tests and deploys on success.
5. Add the deployed `/auth/recovery` URL to Supabase's redirect allow list before using password recovery on Azure.

Supabase stores durable app state, so Azure's deployment filesystem is not used for memory data.

## Planned deployment: Vercel

The root `app.py` exports a top-level Flask `app`, `.python-version` pins Python 3.12, `public/static/` holds static files, and `vercel.json` includes the Jinja templates in the function bundle. Import the same GitHub repository into Vercel, then set the same app secrets as environment variables for the intended environments. Set `PUBLIC_BASE_URL` to the Vercel deployment domain and add `/auth/recovery` to Supabase's redirect allow list.

The app does not write to local disk for durable state. Upload requests are capped below the documented Vercel function body limit. Vercel's Python/Flask runtime is currently documented as Beta, so confirm its current availability and limits before connecting the production domain. See [Vercel's Flask guide](https://vercel.com/kb/guide/ship-a-flask-app-on-vercel) and [Python runtime documentation](https://vercel.com/docs/functions/runtimes/python).

## Security notes

- Never commit `.env`, GitHub credentials, Supabase service-role keys, access/refresh tokens, test passwords, or real personal memories.
- Do not disable RLS or make the image bucket public to fix an authorization error.
- The Flask session contains only short-lived UI state and CSRF token. Supabase access and refresh tokens use HTTP-only cookies; set `COOKIE_SECURE=true` on HTTPS hosts.
- Each database or image request is authorized with the user's access token. Do not add a server-side service-role fallback.
- For real account use, configure email confirmation and recovery links for each deployed hostname in Supabase Auth settings.

