# devops-ai-review

Central repository for reviewing Pull Requests with DeepSeek across many apps, built on
the **GitHub Reusable Workflow** model. Each app repo only needs one thin workflow file
that calls this repo.

This tool repo is **public**; app repos can stay private. The workflow contains no API
key and does not run the app code in the PR.

Current repo: <https://github.com/VNDevWorld/devops-ai-review>.

## How it works

1. The app repo calls the reusable workflow on PR events (`opened`, `synchronize`,
   `reopened`).
2. The workflow checks out the PR code and the tool repo, then builds the diff from the
   base SHA to the head SHA.
3. `scripts/review_pr.py` filters out generated files/lockfiles, splits the diff into
   small parts, loads the prompt for the `tech_stack`, calls DeepSeek and validates the
   JSON result against the real diff.
4. The bot posts **one summary comment** on the PR. Later runs update that comment
   instead of creating duplicates. Enable `inline_comments` to also get per-line comments.
5. If the PR is too large, part of the diff may be skipped; this is always stated in the
   "Scope & limits" section of the comment.

This workflow **does not build or run the app code**. It only reads the diff and runs the
review script from the tool repo.

## Structure

```text
devops-ai-review/
├── .github/
│   └── workflows/
│       └── reusable-pr-review.yml   # Shared workflow
├── prompts/
│   ├── base_prompt.txt              # Common rules
│   ├── ios_swift.txt                # iOS/Swift checks
│   ├── backend.txt                  # Backend checks
│   ├── flutter.txt                  # Flutter/Dart checks
│   └── general.txt                  # Fallback
├── scripts/
│   ├── review_pr.py                 # Review logic + PR comments
│   └── set_repo_secrets.sh          # Set the secret on many private repos
├── examples/
│   └── caller-pr-review.yml         # Template for app repos
├── tests/
│   └── test_review_pr.py
├── docs/
│   └── HUONG-DAN-TESTER.md          # Testing guide for testers (Vietnamese)
├── requirements.txt
└── README.md
```

## Quick setup

### 1. Create the central repo (public)

Create a **public** `devops-ai-review` repo under the owner/org you want, then push the
contents of this directory to it. The team's current repo is
`VNDevWorld/devops-ai-review`.

App repos **can stay private**. Only the tool repo must be public, so that apps under any
owner can call it without an access policy or a cross-repo read token.

Tagging versions is recommended:

```bash
git init
git add .
git commit -m "Add reusable DeepSeek PR review workflow"
git branch -M main
git remote add origin git@github.com:VNDevWorld/devops-ai-review.git
git push -u origin main
git tag v3
git push origin v3
```

Version history:

- `v1`: first release.
- `v2`: adds the `flutter` prompt.
- `v3`: all prompts, logs and comments are in English to reduce token usage, and
  `language` defaults to `en`. Callers on `v1`/`v2` keep working with the old Vietnamese
  prompts.

The tool repo contains only scripts and prompts, no API key or app code. The main risk of
making it public is the supply chain: if the tool repo is modified maliciously, that code
runs with the token and API key of every app that calls it. See
[Security and limitations](#security-and-limitations) for how to protect the repo.

> This version of the workflow does not support a private tool repo. Making it private
> would require a PAT/secret for the checkout step and an access policy for the reusable
> workflow.

### 2. Add the secret

| Secret | Required | Value |
|---|---|---|
| `DEEPSEEK_API_KEY` | Yes | DeepSeek API key |

- **GitHub Team/Enterprise**: you can create an organization secret and share it with
  private app repos.
- **GitHub Free**: organization secrets are **not available to private repos** (public
  repos only), so each private app repo needs its own `DEEPSEEK_API_KEY` repository
  secret. See the script below.
- App repos under a personal account (not an organization) always need a repository secret
  in each repo.
- **Never** commit `DEEPSEEK_API_KEY` to the code. The public tool repo does not review
  itself, so it needs no secret; the key lives only in the app repos/org.
- No extra secret or PAT is needed: the tool repo is public, so `actions/checkout` can
  read it with the workflow's default token.
- In the app repo, Actions permissions must allow actions/reusable workflows from the tool
  repo's owner. If the org uses an allowlist, add `VNDevWorld/devops-ai-review` to it.

Reference: [Access to reusable workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#access-to-reusable-workflows).

#### Set the secret on many private repos

[scripts/set_repo_secrets.sh](scripts/set_repo_secrets.sh) uses the GitHub CLI to set
`DEEPSEEK_API_KEY` on the private repos where the current account has ADMIN permission
(archived repos are skipped):

```bash
gh auth login

# Option 1: the script prompts for the key with hidden input (not saved to shell history)
./scripts/set_repo_secrets.sh VNDevWorld

# Option 2: pass the key through an environment variable, without confirmation
export DEEPSEEK_API_KEY="sk-..."
./scripts/set_repo_secrets.sh VNDevWorld --yes
```

The script also works for a personal owner (`./scripts/set_repo_secrets.sh thanhBkap`) if
the account has admin permission on the repos. Check the result with:

```bash
gh secret list --repo VNDevWorld/<repo-name>
```

GitHub Free limits are described in
[Creating secrets for an organization](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets#creating-secrets-for-an-organization).

### 3. Add the workflow to each app repo

Copy `examples/caller-pr-review.yml` to `.github/workflows/ai-pr-review.yml` in the app
repo, then edit:

```yaml
jobs:
  review:
    uses: VNDevWorld/devops-ai-review/.github/workflows/reusable-pr-review.yml@v3
    with:
      tech_stack: ios
      tool_ref: v3
      tool_repo: VNDevWorld/devops-ai-review
      language: en
```

- The current tool repo is `VNDevWorld/devops-ai-review`.
- `tech_stack`: `ios` (or `swift`/`ios_swift`), `backend`, `flutter`, or `general`.
- `tool_ref` must match the ref in the `uses` line. If `uses` is `@main`, set
  `tool_ref: main`; if `uses` is `@v3`, set `tool_ref: v3`.
- Apps under an owner other than `VNDevWorld` (e.g. repos under `thanhBkap`) can use this
  public repo too, but must pass `tool_repo: VNDevWorld/devops-ai-review`.
- If the tool repo is renamed or moved to another owner, update `tool_repo` accordingly.

The template already declares the required permissions:

```yaml
permissions:
  contents: read
  issues: write
  pull-requests: write
```

The app repo's `GITHUB_TOKEN` must also be allowed to write comments/reviews. If the
org/repo blocks write permissions for workflows, enable them in the Actions settings or
check the org policy.

### 4. Verify

Open a test PR in the app repo. Expected:

- The `review` job succeeds.
- There is one bot comment titled `## 🤖 AI PR Review`.
- After pushing another commit to the PR, the existing comment is updated and no new
  comment is created.

When changing the tool, create a new tag (`v4`, `v5`...) and update `uses` + `tool_ref`
in the app repos.

## Reusable workflow inputs

| Input | Default | Meaning |
|---|---|---|
| `tech_stack` | `general` | Prompt to use: `general`, `ios`, `backend`, `flutter` |
| `tool_repo` | `OWNER/devops-ai-review` of the calling repo | Public repo containing the script/prompts |
| `tool_ref` | `main` | Tool repo branch/tag/commit |
| `model` | `deepseek-chat` | DeepSeek model |
| `language` | `en` | Language of the summary/findings (`en`, `vi`, ...); comment headings are always in English |
| `inline_comments` | `false` | Enable per-line comments |
| `max_chunks` | `6` | Maximum number of DeepSeek calls per PR |

Secrets:

| Secret | Required | Meaning |
|---|---|---|
| `DEEPSEEK_API_KEY` | Yes | Calls the DeepSeek API |

With `inline_comments` enabled, the bot creates one review per commit; GitHub keeps
comments from older commits and marks them as outdated. By default the tool posts at most
15 inline locations per run; every finding is still in the summary comment.

## Prompts by stack

- `general`: common rules for any project.
- `ios`: retain cycles, concurrency/MainActor, force unwrap, lifecycle, privacy,
  ATS/App Store, iOS compatibility.
- `backend`: injection, authz/IDOR, transactions/idempotency, migrations, API contracts,
  N+1, retry/timeout, logging/PII.
- `flutter`: dispose/controller lifecycle, BuildContext after await, null safety,
  isolates, rebuild/perf, platform channels, permissions, secure storage, deep links.
- `base_prompt.txt`: common rules, JSON format, severity levels, prompt injection
  protection and the finding limit.

Keep prompts in English: Vietnamese text uses noticeably more tokens for the same content,
and a test enforces ASCII-only prompts.

To add a stack, add a prompt file to `prompts/` and a mapping to `STACK_PROMPT_FILES` in
`scripts/review_pr.py`. You can also extend the description of the workflow's `tech_stack`
input.

## Limits / advanced configuration

The values below are environment variables of the script. The defaults suit most PRs; to
change them, add them to the `env` of the `Run AI review` step in
`.github/workflows/reusable-pr-review.yml`.

| Variable | Default | Meaning |
|---|---|---|
| `MAX_FILES` | `50` | Maximum number of files reviewed |
| `MAX_CHUNK_CHARS` | `36000` | Maximum size of one diff part sent to the AI |
| `MAX_TOTAL_CHARS` | `160000` | Maximum total diff characters |
| `MAX_CHUNKS` | `6` | Maximum number of API calls |
| `MAX_FINDINGS_PER_CHUNK` | `10` | Maximum findings per part |
| `MAX_FINDINGS_TOTAL` | `40` | Maximum findings in the comment |
| `INLINE_MAX_COMMENTS` | `15` | Maximum inline comments |
| `DEEPSEEK_MAX_TOKENS` | `2500` | Maximum output tokens |
| `DEEPSEEK_TIMEOUT` | `180` | Timeout per request (seconds) |
| `DEEPSEEK_THINKING` | empty | E.g. `enabled` if the model supports thinking |
| `DEEPSEEK_REASONING_EFFORT` | empty | E.g. `high` if the model supports it |
| `LOG_LEVEL` | `INFO` | Log level |

File filters live in two places: the pathspec in the workflow and `EXCLUDED_GLOBS` in the
script. Update both when adding a file type to skip.

## Run locally

Nothing needs to be pushed to GitHub, but this still calls the DeepSeek API:

```bash
# 1. Run in the app repo to review, to create the diff
git diff --no-ext-diff --no-color --no-prefix --unified=3 origin/main...HEAD > /tmp/pr.diff

# 2. Run in the devops-ai-review directory
cd /path/to/devops-ai-review
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

DEEPSEEK_API_KEY="sk-..." \
DRY_RUN=1 \
DIFF_FILE=/tmp/pr.diff \
GITHUB_REPOSITORY=owner/app \
PR_NUMBER=123 \
TECH_STACK=ios \
python scripts/review_pr.py
```

`DRY_RUN=1` only prints the summary comment to stdout and does not post or update anything
on GitHub. `DEEPSEEK_API_KEY` is still required.

## Run tests

```bash
python -m unittest discover -s tests -v
```

The tests make no network calls. They cover the diff parser, file filtering, chunking,
JSON parsing, validating findings against real lines, comment rendering and prompt
selection.

Testing guide for testers (Vietnamese): [docs/HUONG-DAN-TESTER.md](docs/HUONG-DAN-TESTER.md).

## Security and limitations

- **Data leaves GitHub:** The diff/code is sent to the DeepSeek API. Check your
  organization's data policy before using this on sensitive repos.
- **The AI can be wrong:** Reviews are for reference only. Do not make this job a required
  check unless you have a process for handling false positives.
- **Prompt injection:** The diff is untrusted data; the prompt warns about it, uses a
  random boundary, and the output is validated against the diff. This reduces the risk but
  does not eliminate it. With `inline_comments` enabled the bot can write review comments,
  so consider carefully before using it on PRs from strangers.
- **Fork PRs:** PRs from forks of public repos do not receive secrets and their
  `GITHUB_TOKEN` is usually read-only, so the bot cannot comment. The template uses
  `pull_request`, not `pull_request_target`. Do not switch to `pull_request_target` unless
  you fully understand the risk of exposing secrets to untrusted code.
- **Token permissions:** The tool repo is public, so no PAT/extra secret is needed.
  `DEEPSEEK_API_KEY` exists only in the app repo's secrets. The bot only gets
  `contents: read`, `issues: write` and `pull-requests: write`.
- **Supply chain of the public tool repo:** Code in the tool repo runs in app repos with
  the app's token and API key. If the tool repo or a release tag (e.g. `v3`) is hijacked or
  modified maliciously, every app that calls it can be affected. Protect `main` and the
  tags, enable 2FA, require review for changes, prefer hosting the repo under an
  organization, and consider pinning callers to a full commit SHA.
- **Public exposure:** Outsiders can read/copy the prompts and call the workflow with
  their own repo, token, runner and API key. They cannot read your app secrets. Do not put
  confidential data in the prompts or the tool repo.
- **Tool version:** Two refs must match: the workflow ref (`uses: ...@v3`) and
  `tool_ref: v3`. Pin both to avoid running mismatched workflow and script versions.
- **Actions pinning:** The workflow uses `actions/checkout@v4` and
  `actions/setup-python@v5`. For stricter control, pin them to commit SHAs and use
  Dependabot for updates.

### Checklist before making the tool repo public

- [ ] The repo belongs to an organization (recommended), and everyone with write access
  has 2FA enabled.
- [ ] Protect the `main` branch and release tags (`v1`, `v2`...); limit who can merge.
- [ ] Scan the full git history to make sure no `.env`, PAT or API key was ever committed.
- [ ] Do not store app secrets in the tool repo; keep `DEEPSEEK_API_KEY` only in the app
  repos/org.
- [ ] Enable secret scanning/push protection if available.
- [ ] Review every dependency and workflow change carefully; consider pinning callers by
  SHA.

## Design notes

1. The tool repo is public, so its checkout uses the default token, with no PAT or
   cross-repo access policy. Making it private requires adding a secret/PAT and
   configuring access.
2. The workflow checks out `refs/pull/<n>/head` and fetches the base SHA instead of
   relying on `origin/${{ github.base_ref }}` (which does not always exist) or the merge
   ref (which fails easily when the PR has conflicts).
3. Permissions are declared explicitly: `contents: read`, `issues: write`,
   `pull-requests: write`.
4. The script filters and splits the diff, retries the API, parses JSON, validates
   line/path and upserts the comment. It posts nothing if the filtered diff is empty.
5. Inline review comments are optional; by default only one summary comment is posted to
   avoid duplicates and reduce noise.
6. It does not install `openai`; it uses `requests` directly against the OpenAI-compatible
   API to avoid an unnecessary dependency.

## Troubleshooting

| Symptom | Common cause |
|---|---|
| `Resource not accessible by integration` | Missing `issues: write` / `pull-requests: write` in the caller, or an org policy blocks write permissions |
| Tool repo checkout fails with `Repository not found` | The tool repo is not public, the owner/name is wrong, or `tool_repo` is incorrect |
| Reusable workflow not found | The app repo is not allowed to use public workflows, the tool repo owner/name is wrong, or the tag does not exist |
| Head/base commit not found | Checkout/base fetch failed or the PR ref no longer exists; check the `Build pull request diff` step log |
| DeepSeek returns `401` | `DEEPSEEK_API_KEY` is wrong or expired |
| Org secret not visible in a private repo | GitHub Free does not expose organization secrets to private repos; use a repository secret or `scripts/set_repo_secrets.sh` |
| No comment at all | The diff is empty or only contains lockfiles/pbxproj/generated/binary files; look for `No comment posted` in the log |
| Bot reports "Incomplete review" | An API/JSON error affected part of the diff; check the job log. The job fails so that you do not miss it |
| Fork PR is not reviewed | Secrets are not available to PRs from forks; see the security section |
