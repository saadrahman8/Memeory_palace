# Memory Palace: Technical Report

Cloud Computing group project. Fill every [ ] field with your own evidence.

## Application
Flask app for private memory cards. Modules: accounts, memory cards, timeline, vault, search. Supabase provides authentication, Postgres with row level security, and private image storage.

## System architecture
```mermaid
flowchart LR
  U[Browser] -->|HTTPS| A[Azure App Service: Linux container, Gunicorn + Flask]
  A --> S[(Supabase Auth, Postgres, Storage)]
  R[Docker Hub] -->|image pull| A
```

## Jenkins pipeline
```mermaid
flowchart LR
  P[Push] --> W[Webhook] --> C[Checkout] --> D[Install] --> T[Test] --> B[Docker build]
  B -->|main only| H[Push image] --> Z[Deploy] --> V[Verify /healthz version]
```

## GitHub Actions pipeline
```mermaid
flowchart LR
  E[Push or PR to main] --> J1[Job: install, test, build]
  J1 -->|push to main only| J2[Job: push image, Azure login, deploy, verify]
```

## Design decisions
- Images are tagged with the commit SHA, so every release is traceable and rollback is a redeploy.
- /healthz returns the SHA, so verification fails if the old container still serves.
- Credentials live in GitHub Secrets and Jenkins Credentials.
- Azure authentication: [service principal secret or OIDC, and why]

## Jenkins and GitHub Actions compared
| Point | Jenkins | GitHub Actions |
| --- | --- | --- |
| Hosting | You run the server and agent | GitHub runs the runners |
| Configuration | Jenkinsfile (Groovy) | YAML |
| Trigger | Webhook you configure | Built in |
| Secrets | Jenkins Credentials | Repository secrets |
| Upkeep | Updates and plugins are your job | Action versions only |
| Our experience | [ ] | [ ] |

## Testing and failure results
| Scenario | What we did | Result | Screenshot |
| --- | --- | --- | --- |
| A success | [ ] | [ ] | [ ] |
| B failed test | [ ] | [ ] | [ ] |
| C new release | [ ] | [ ] | [ ] |
| D recovery | [ ] | [ ] | [ ] |

## Monitoring
[Logs, alert, availability check]

## Problems and fixes
[ ]

## Team contributions
| Member | Work | PRs |
| --- | --- | --- |
| [ ] | [ ] | [ ] |

## Links
Repository: https://github.com/saadrahman8/Memeory_palace
Docker Hub: [ ]
Azure: [ ]
