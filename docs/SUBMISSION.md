# Project 2 final submission

Repository to submit: **https://github.com/ChaitanyaNirantar/MarketMinds**.

The instructor evaluates pushed GitHub code. Before submitting, confirm the final submission PR is merged into `main` and the checks on that commit pass. A local checkout or an unmerged branch does not update the repository's default submission version.

## Requirement coverage

| Requirement | Implementation / evidence |
| --- | --- |
| Functional Django app | Models and migrations in `backend/api/`; API views, session login, model-driven campaign report URLs and a validated results ModelForm in `backend/web/` |
| Django templates | Inherited base layout, reusable citation/post/stat partials, landing page, login, campaign list and reports |
| Meaningful AI | Document upload → extraction → embeddings → owner-scoped retrieval → strategy/posts/recommendation → citation validation → explicit acceptance; see `README_AI.md` |
| Data handling | Owner-scoped campaigns, private uploads, saved AI jobs, results and CSV exports; no seeded account is required |
| Evaluation and reliability | Automated API/web/deployment tests; original measured model reports and failure analysis in `docs/RAG_EVALUATION.md` and `docs/evaluation/` |
| Security and production awareness | Password validation, token revocation, ownership checks, quotas, private uploads, production secret checks, HTTPS configuration and disabled production demo-reset API |
| Reproducibility | Root `requirements.txt`, pinned backend dependencies, npm lockfile, Windows/macOS/Linux instructions, environment example, Dockerfile and Render Blueprint |
| Repository hygiene | Credentials, environment files, databases, uploads, logs, build output and model weights excluded; no real provider keys are needed for offline tests |

## Verification from a fresh checkout

Use Python 3.12 and Node.js 22.12+. Follow [README setup](../README.md) to create the environment. On Windows replace `backend/.venv/bin/python` with `backend/.venv/Scripts/python`.

```sh
backend/.venv/bin/python -m pip install -r requirements.txt
npm ci
npm run build
backend/.venv/bin/python backend/manage.py test api web --noinput
backend/.venv/bin/python -m unittest discover -s scripts -p test_deployment.py
backend/.venv/bin/python backend/manage.py makemigrations --check --dry-run
backend/.venv/bin/python backend/manage.py collectstatic --noinput
```

GitHub Actions runs these on Linux and Windows, plus a production-process smoke test on Linux and an npm dependency audit. Production secrets are generated privately in tests; the tests do not use real AI keys, production data or uploaded customer files.

The submission combines the post-price/image fixes from PR #7 and deployment work from PR #9 with the existing reports, export and evaluation work. Deployment notes retain the teammate's recorded hosting measurements and identify the measured commit. They do not claim that the hosted fork already serves this final commit.

## Actual product walkthrough

Local verification on December 8, 2026: **113 Django tests and seven deployment tests passed** on Windows/Python 3.12; migration drift check, TypeScript check, Vite production build and static collection passed. Both dependency audits reported **zero known vulnerabilities** for the evaluated dependencies. A disposable headless Chrome run passed signup, knowledge-base empty state, token persistence, deep-link reload, 390-pixel layout and protected report login. Linux process/Docker checks must be confirmed by CI or a Linux host; they were not executed locally on this Windows checkout.

1. Start the API, one AI worker and the React development server. Keep Ollama running for local embeddings, or configure hosted embeddings in both API and worker environments.
2. Sign up with a new account. Set the business profile and upload the fictional documents under `docs/examples/nexora/`, using the appropriate categories. Wait for indexing.
3. Enter a goal, generate a strategy, inspect its exact document citations and accept one idea.
4. Draft posts, review and approve a draft, then schedule it. Publishing remains simulated.
5. Record results, inspect analytics and generate a recommendation. Visit Django `/reports/`, sign in separately with the same account and use the results form and CSV exports.

The automated suite mocks AI services. The saved model evaluations are historical real runs. A fresh hosted end-to-end AI run requires working private provider credentials; offline checks and a health endpoint do not prove live inference readiness. Free Render storage is ephemeral, so retain the fictional input files and keep a local demonstration available.

## Canvas handoff

- Submit the repository URL above after verifying `main` contains the final changes.
- Record/upload the actual product demonstration yourself, at most three minutes, using the assignment's four time blocks.
- Confirm the instructor can open the repository and video link. Only one Canvas submission is required per team.

No video has been recorded or uploaded by this preparation work. No Canvas submission or hosting-dashboard change is performed by the repository checks.
