# Memory Palace — Product and Build Requirements

## 1. Goal

Build Memory Palace as a usable, privacy-focused Flask web application based on the supplied Figma file. It lets a person record, organize, search, revisit, and remove meaningful personal memories. The same application must run locally, deploy to Azure App Service through the assignment's GitHub Actions workflow, and remain compatible with a planned Vercel deployment.

## 2. Intended users and data

- Each person uses a private account and can access only their own memory cards and images.
- Memory text and portraits may be sensitive. The app must default to private access and must not include real example memories or shared demo credentials.
- The app stores account credentials with Supabase Auth, card records in Supabase Postgres, and image files in a private Supabase Storage bucket.

## 3. Functional requirements

### Accounts and sessions

- Users can register, sign in, and sign out.
- Users can request a password reset by email and set a new password using a one-time recovery link.
- Password handling and account identity are delegated to Supabase Auth; the app does not store or log passwords.
- A signed-in session is maintained using secure, HTTP-only cookies; tokens are refreshed or the user is sent back to sign in when a session expires.
- Protected pages and actions redirect unauthenticated visitors to sign in.

### Memory cards

- A signed-in user can create a card with person name, relationship, symbolic title, emotional resonance, memory text, optional portrait, and optional symbolic artwork.
- A user can view cards, edit card text and images, and permanently delete a card with a clear confirmation.
- Every read, write, update, delete, upload, and image access is scoped to the signed-in user. Postgres Row Level Security and Storage policies enforce ownership server-side.
- Images are validated for permitted type and size. Uploaded files are stored privately in Supabase Storage and rendered through short-lived signed URLs.

### Archive views

- Dashboard displays the user's cards in a responsive constellation-style grid, with an empty state when there are no cards.
- Timeline lists the user's cards newest first.
- Vault displays symbolic artwork for the user's cards.
- Search finds matches across person, relationship, title, feeling, and memory text, limited to the signed-in user.
- A card can be viewed in front/back states and navigated back to archive views.

### Design and usability

- Recreate the supplied Memory Palace Figma visual language: deep indigo starfield, restrained glass panels, violet/lavender accents, high contrast text, image-led cards, and mobile bottom navigation.
- Implement responsive layouts for narrow phones and desktop browsers; no horizontal overflow at 320 CSS pixels.
- Forms have visible labels, keyboard focus indicators, useful validation messages, and accessible button/link names.
- Upload forms show the selected filename and give clear size/type guidance.

## 4. Non-functional requirements

- **Privacy:** Supabase secret/service-role keys never appear in the browser, repository, workflow output, or client-visible HTML. Use the publishable key with a user access token; enforce RLS.
- **Session security:** `SECRET_KEY` must be configured in hosted environments. Use HTTPS-only, HTTP-only, SameSite cookies in production. Protect state-changing form requests against CSRF.
- **Data durability:** Do not rely on local disk or SQLite for production state. Serverless instances and deployment filesystems are not a durable database or upload store.
- **Reliability:** Handle missing environment variables, expired sessions, storage errors, duplicate account creation, empty search, and missing cards with clear recoverable errors.
- **Maintainability:** Keep routes, persistence/auth helpers, templates, static assets, migrations, and tests separated and documented.
- **Observability:** Log operational errors without logging passwords, access/refresh tokens, private memory text, signed URLs, or image contents.
- **Performance:** Paginate archive/search results, request only needed database fields, and avoid large image uploads. Keep function dependencies and bundled assets small.

## 5. Target environments and constraints

### Local development

- Windows 10/11, Visual Studio Code, Python 3.12, Git, and PowerShell.
- Local config comes from an ignored `.env` file; `.env.example` contains names and safe placeholder values only.
- Tests run without a live Supabase project by mocking the auth/data/storage boundary. A separate opt-in integration check may use a non-production Supabase project.

### Assignment deployment — Azure App Service

- Linux App Service, Python 3.12, Flask WSGI object `app` in root `app.py`, Gunicorn startup command.
- GitHub Actions runs on pushes to `main`, prepares Python, installs `requirements-dev.txt`, runs the test suite, signs in to Azure using the required assignment credential method, and deploys only if tests pass.
- Azure settings include `SCM_DO_BUILD_DURING_DEPLOYMENT=true`, `SECRET_KEY`, Supabase Project URL, and Supabase publishable key.
- Choose a plan available to the student's subscription and check its estimated charge/remaining credit before creation. No paid tier may be assumed free.

### Planned deployment — Vercel

- Keep a top-level Flask `app` instance in `app.py`; use Python 3.12 and requirements supported by Vercel Functions.
- Static files live in `public/static/`; Flask serves this directory locally and on Azure, while Vercel can serve the same assets from its public directory.
- All durable state and uploads use Supabase. Do not write database files/uploads to the function filesystem.
- Keep serverless request bodies below Vercel's documented 4.5 MB payload limit; validate image size before upload or use direct signed uploads if larger images are later required.
- Store secrets as Vercel environment variables for Development, Preview, and Production as appropriate. Never reuse development credentials in production.
- Vercel Python/Flask runtime is currently documented as Beta. Confirm current plan/runtime availability before deployment.

## 6. Technology choices

| Area | Choice | Reason |
| --- | --- | --- |
| Web framework | Flask | Required/preferred app framework and matches the supplied project. |
| Runtime | Python 3.12 | Available in both target platforms and consistent with the assignment workflow. |
| Identity | Supabase Auth | Managed password auth, user identity, and sessions. |
| Database | Supabase Postgres + Data API | Durable across both platforms; supports Row Level Security for per-user privacy. |
| Images | Private Supabase Storage bucket | Persistent object storage with access policies and signed URLs. |
| Hosting | Azure App Service first; Vercel planned | Satisfies the assignment and preserves a serverless deployment path. |
| Tests | pytest; Flask test client; mocked Supabase boundary | Exercises routes and ownership rules without exposing live secrets. |

## 7. Acceptance criteria

1. A new user can register, sign in, and sign out; passwords are not stored by the Flask application.
2. An unauthenticated visitor cannot view archive pages, card details, or private images.
3. User A cannot read, edit, delete, search, or fetch an image belonging to User B, even by guessing/changing a card ID or storage path.
4. A signed-in user can create, view, edit, search, and delete their cards; changes persist across app restarts/deployments.
5. A card without an image and an account with no cards render useful empty/default states.
6. Invalid/oversized uploads and missing configuration return actionable errors and do not leak tracebacks or tokens.
7. CSRF-invalid state-changing requests are rejected; valid forms work.
8. Mobile and desktop layouts render without horizontal overflow; keyboard users can complete core flows.
9. `pytest` passes locally using the documented development setup.
10. The Azure deployment workflow runs those tests with `python -m pytest -q` before authenticating and deploying.
11. The repository contains a consistent Azure workflow and Vercel-ready entrypoint/config, with no secrets or local data committed.

## 8. Explicitly out of scope for the first release

- Public sharing, social feeds, public profiles, AI-generated memories, payments, multi-factor authentication, and administrative access to user content.
- Supabase service-role access from request handlers. Any future admin job must be isolated and specifically reviewed.
- High-volume production guarantees, formal compliance certification, or cross-region disaster recovery.

## 9. Source constraints checked

- [Vercel Python runtime and Flask entrypoint documentation](https://vercel.com/docs/functions/runtimes/python)
- [Deploy a Flask app on Vercel](https://vercel.com/kb/guide/ship-a-flask-app-on-vercel)
- [Supabase Flask/Python quickstart](https://supabase.com/docs/guides/getting-started/quickstarts/flask)
- [Supabase Storage access control](https://supabase.com/docs/guides/storage/security/access-control)
