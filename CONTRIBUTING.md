# Contributing and publishing

Use Python 3.13, PostgreSQL 17 and the frontend npm lockfile. Read [AGENTS.md](AGENTS.md) before editing. Keep changes focused, use isolated databases, avoid storing credentials, and include an Alembic migration for any schema change. Update [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) with actual checks and limits.

## Verify changes locally

- Configure a new verification database using an authorized migration owner. Run Alembic, seed the fictional data, and provision a restricted runtime.
- Run `python scripts/verify_runtime.py` with the runtime URL, the owner-only repeatable seed test with the owner URL, and the remaining pytest tests with the runtime URL.
- Run `npm --prefix frontend run build`, then run the browser suites against a separate loopback frontend and API. Use private generated verification credentials.
- Rerun dependency and secret scanning. Review the staged file list and screenshot metadata. Keep database archives, role passwords, mail, audit exports, fitted artifacts and local logs outside Git.

## GitHub publication after approval

Recommended repository name is **pharma-intelligence-platform**. The current workspace was initialized without a first commit or configured remote. Obtain the project owner's approval for public release, the author attribution, an open-source license and any screenshots. MIT is recommended for simple public reuse. No license file has been applied.

After approval, create an empty repository at [GitHub New Repository](https://github.com/new) under the approved account. Skip GitHub's initial README, ignore file and license options so that the reviewed workspace supplies those files. Authenticate with Git Credential Manager or configured SSH. Keep access tokens out of remote URLs and commands. [GitHub import instructions](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)

```powershell
git status --short
git add --dry-run .
git add .
git diff --cached --name-status
git diff --cached --check
git commit -m "Release PIAP v1.0.0 portfolio candidate"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-ACCOUNT/pharma-intelligence-platform.git
git remote -v
git push -u origin main
```

After the approved push, open Actions and review the actual verification and container jobs. Resolve failures and review artifacts before creating an annotated tag and release.

```powershell
git tag -a v1.0.0 -m "PIAP v1.0.0"
git push origin v1.0.0
```

Create a GitHub draft release for `v1.0.0` using [RELEASE_NOTES.md](RELEASE_NOTES.md), verify the public README links, and publish only after the owner approves. A passing hosted CI badge should reflect an actual successful run.
