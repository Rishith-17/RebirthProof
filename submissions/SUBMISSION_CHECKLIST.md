# Submission checklist

Prepared in this repository:
- [x] Source, MIT `LICENSE`, `.env.example` and `.gitignore` (no databases, sessions, venvs or node_modules committed)
- [x] `.kiro/` committed: 8 specs, 3 steering files, 2 hooks
- [x] `README.md` with screenshots, architecture, results, install steps, security model, Kiro usage and license
- [x] `KIRO_USAGE.md`, `docs/BENCHMARK.md` + `docs/benchmark.json`, `docs/DEPLOY.md`, `FINAL_RELEASE_REPORT.md`
- [x] Backend 144/144 and Playwright end-to-end results recorded in `FINAL_RELEASE_REPORT.md`
- [x] `submissions/DEVPOST.md`, `DEMO_SCRIPT.md`, `STARTUP.md`, `BLOG.md`
- [x] Static recorded-evidence landing page: `site/index.html`
- [x] Local tag `v1.0.0-kiroween`

Owner actions (not done by the agent):
- [ ] Confirm the license choice (MIT, "RebirthProof contributors") and the copyright holder name.
- [ ] Create or push to the public GitHub repository, then push the tag: `git push origin master --tags`.
- [ ] Record and upload the demo video (under 3 minutes) by following `DEMO_SCRIPT.md`; add the link to Devpost.
- [ ] Optional: host the restricted public demo on a dedicated Docker VM per `docs/DEPLOY.md`, then verify `GET https://<host>/api/health` reports `public_demo: true` before linking it.
- [ ] Optional: publish `site/` (for example GitHub Pages from the repository root) and add the real URLs.
- [ ] Optional live AI: set `RP_BEDROCK_MODEL_ID` and run `aws login`, then run one `POST /api/ai/smoke` and an Ask Your Legacy question in Bedrock mode.
- [ ] Paste `DEVPOST.md` into Devpost, choose categories, add the repository and video links, and submit.
- [ ] Publish `BLOG.md` if a blog post is part of the entry.
