# Remaining work

Run these in order. Tick each box and save the screenshot named beside it in docs/screenshots/.

## 1. Merge
- [ ] Open PR #3. Click Edit beside the title. Change base to main. Wait for checks. Merge.
- [ ] Apply remaining-work.patch on a new branch, open a PR, have a teammate review it, merge.

## 2. Accounts and settings
- [ ] Supabase: run the SQL in supabase/migrations, set Site URL and /auth/recovery redirect.
- [ ] Docker Hub: create repository and access token.
- [ ] Azure: confirm the App Service is Linux. Set SECRET_KEY, COOKIE_SECURE=true, PUBLIC_BASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY.
- [ ] GitHub variables: AZURE_WEBAPP_NAME, AZURE_RESOURCE_GROUP, AZURE_WEBAPP_URL, DOCKERHUB_REPOSITORY.
- [ ] GitHub secrets: AZURE_CREDENTIALS, DOCKERHUB_USERNAME, DOCKERHUB_TOKEN.
- [ ] Jenkinsfile: replace REPLACE_WITH_DOCKERHUB_USERNAME. Commit through a PR.

The brief prefers OIDC. The workflow uses a service principal secret. If your tenant allows app registrations, add a federated credential for branch main, add `id-token: write` permission, and pass client-id, tenant-id, subscription-id to azure/login. If it does not allow them, state this in the report.

## 3. Jenkins
- [ ] Run Jenkins on a VM with Docker, Python 3.12 with venv, Azure CLI, curl. The stock jenkins/jenkins image lacks these.
- [ ] Add the five credentials from jenkins-setup.md.
- [ ] Create a Multibranch Pipeline. Add a GitHub webhook to <jenkins-url>/github-webhook/. A local Jenkins needs a public address for this.
- [ ] Screenshot: dashboard, webhook delivery, green run.

Both pipelines fire on a push to main and deploy to one app. They use the same commit tag. During scenarios, disable the one you are not showing.

## 4. Git and GitHub evidence
- [ ] Every member commits from their own account and opens at least one PR.
- [ ] Every member reviews one PR.
- [ ] Add collaborators, create Issues with assignees, add them to a GitHub Project.
- [ ] Show init, clone, add, commit, push, pull, fetch, branch, switch, merge, status, log.
- [ ] Merge conflict: two members branch from main and edit the same README line differently. Merge the first PR. On the second branch run `git fetch; git merge origin/main`, fix the markers, commit, push. Screenshot.

## 5. Docker
- [ ] docker build, run, logs, stop, rm. Push to Docker Hub. Pull and run on a second machine.

## 6. Scenarios
- [ ] A: change visible text, merge, confirm on Azure. Screenshot run and page.
- [ ] B: on a branch, change the expected value in a test, open a PR, capture the failed Test stage, revert. Do this in both tools. For Jenkins, use the branch build.
- [ ] C: ship one small feature through a PR.
- [ ] D: note the last good commit SHA. Deploy it again:
      `az webapp config container set -g <group> -n <app> --container-image-name <user>/memory-palace:<sha>`
      then `az webapp restart -g <group> -n <app>`. Confirm /healthz shows that SHA. Then `git revert` the bad commit so the next run does not redeploy it.

## 7. Monitoring
- [ ] App Service: enable application logging, open Log stream. Deployment Center: open logs.
- [ ] Azure Monitor: add a metric alert on HTTP 5xx.
- [ ] Availability test on /healthz through Application Insights. Check cost first.
- [ ] Screenshot each.

## 8. Submit
- [ ] Repo URL, Docker Hub URL, Azure URL.
- [ ] Screenshots: Jenkins, Actions, Azure success, failed run.
- [ ] docs/REPORT.md filled in, exported to the format your instructor wants.
- [ ] Each member explains the full pipeline aloud once.
