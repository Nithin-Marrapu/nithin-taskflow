# Git workflow for Kairo

How changes get from a laptop into `main`, and the Git skills the review asks for, with the exact
commands. Commands are for PowerShell or Git Bash on Windows and work the same on Linux.

---

## 1. Branches

| Branch | What it is | Who writes to it |
|---|---|---|
| `main` | What runs on the VM. Always deployable. | Only merges from `develop` (through a PR) |
| `develop` | Finished, reviewed work waiting for the next release. | Only merges from feature branches (through PRs) |
| `feature/<name>` | One module or change, e.g. `feature/kanban-board` | You, with small commits |
| `fix/<name>` | A bug fix, e.g. `fix/task-status-update` | You |
| `docs/<name>` | Documentation only, e.g. `docs/api-documentation` | You |
| `chore/<name>` | Tooling, CI, templates, e.g. `chore/git-workflow` | You |

Nobody commits straight to `main` or `develop`. GitHub enforces that with **branch protection**
(section 3).

## 2. Branches for the phase 2 modules

Each module was built on its own branch, one after the other, each starting where the previous one ended:

```
main
 └─ develop
     └─ chore/git-workflow         PR template, CI on develop, uploads ignored
         └─ feature/kanban-board   Review column, saved card order, board API + UI
             └─ feature/project-archive
                 └─ feature/attachments
                     └─ feature/issues
                         └─ feature/notifications
                             └─ docs/scope-modules   README, API docs, this guide
```

Merge the PRs **in this order**. After one is merged into `develop`, GitHub automatically shrinks the
next PR to just its own commits.

## 3. One-time GitHub setup

1. **Create `develop`** from `main` and push it:
   ```
   git checkout main
   git pull
   git checkout -b develop
   git push -u origin develop
   ```
2. **Make `develop` the default branch:** GitHub → repo → **Settings → General → Default branch** →
   `develop`. New PRs then target it automatically.
3. **Protect `main` and `develop`:** **Settings → Branches → Add branch protection rule** (or
   **Rulesets**), once for `main` and once for `develop`:
   - ✅ Require a pull request before merging (1 approval if a reviewer is available)
   - ✅ Require status checks to pass → pick the CI jobs (backend tests, frontend build)
   - ✅ Do not allow bypassing the above settings
   - ❌ Allow force pushes

## 4. Everyday flow for one change

```
git checkout develop
git pull                                  # start from the latest develop
git checkout -b feature/short-name        # create AND switch to the branch

# ... edit code ...
git status                                # what changed?
git diff                                  # look at the change before committing
git add backend/app/services/task_service.py
git commit -m "feat(tasks): save card order on the board"

git push -u origin feature/short-name     # first push; afterwards just: git push
```

Then on GitHub: **Compare & pull request** → base `develop` ← compare `feature/short-name`. The
description template fills in by itself (summary, implementation, test evidence, checklist).

### Commit messages

`<type>(<area>): <what changed, in the present tense>` and, if needed, a blank line and the reasons.

| Type | When |
|---|---|
| `feat` | New behaviour users can see |
| `fix` | A bug fix |
| `docs` | Documentation only |
| `test` | Tests only |
| `refactor` | Code change with no behaviour change |
| `chore` | Tooling, CI, dependencies |

Good: `fix(attachments): drop the one-owner CHECK constraint, which MySQL refuses`
Bad: `changes`, `fixed stuff`, `final final 2`

Keep each commit to **one idea**. If the message needs the word "and" twice, it's probably two commits.

## 5. Keeping your branch up to date with `develop`

Someone else merged into `develop` while you were working. Two ways to bring their work in:

**Merge** (safe, keeps history exactly as it happened, adds a merge commit):
```
git checkout feature/short-name
git fetch origin
git merge origin/develop
git push
```

**Rebase** (replays your commits on top of the new develop, so history stays a straight line):
```
git checkout feature/short-name
git fetch origin
git rebase origin/develop
git push --force-with-lease               # needed because the commits were rewritten
```
Rule: **only rebase branches nobody else is working on.** `--force-with-lease` refuses to overwrite
the remote if someone pushed in the meantime, unlike `--force`.

## 6. Resolving a merge conflict

A conflict means two branches changed the **same lines**. Git can't guess which version is right, so
it stops and asks you.

```
git merge origin/develop
# CONFLICT (content): Merge conflict in backend/app/api/__init__.py
git status                                # lists the files "both modified"
```

The file now contains both versions:
```
<<<<<<< HEAD
    attachments,
=======
    issues,
>>>>>>> origin/develop
```
- Between `<<<<<<< HEAD` and `=======`: **your** branch's lines.
- Between `=======` and `>>>>>>>`: the **incoming** lines from develop.

Decide what the code should be. Usually you need **both**:
```
    attachments,
    issues,
```
Delete the three marker lines, then:
```
git add backend/app/api/__init__.py
git commit                                # (or: git rebase --continue, if you were rebasing)
cd backend
pytest                                    # always re-run the tests after resolving
```
Changed your mind halfway through? `git merge --abort` (or `git rebase --abort`) puts everything back.

**How to explain a resolution in the review:** "Both branches added a router to the same import list.
They don't depend on each other, so I kept both lines, in alphabetical order, and re-ran the tests."

### Practise one safely (for the demo)

```
git checkout develop
git checkout -b practice/conflict-a
# change the first line of README.md to "# Kairo (A)" and save
git commit -am "docs: title A"

git checkout develop
git checkout -b practice/conflict-b
# change the same line to "# Kairo (B)" and save
git commit -am "docs: title B"

git merge practice/conflict-a             # → CONFLICT in README.md
# open README.md, pick one title, remove the markers
git add README.md
git commit -m "Merge practice/conflict-a: keep title B"

# clean up afterwards
git checkout develop
git branch -D practice/conflict-a practice/conflict-b
```

## 7. Reverting a bad commit safely

A commit that broke something is already in `develop` (other people have it). **Don't rewrite history**;
add a new commit that undoes it:

```
git log --oneline                         # find the bad commit, e.g. 9f00e5a
git revert 9f00e5a                        # creates "Revert '...'" with the opposite change
git push
```
- `git revert` is safe on shared branches: history only moves forward.
- `git reset --hard` rewrites history. Use it **only** on your own, never-pushed work.
- To revert a merge commit, say which parent to keep: `git revert -m 1 <merge-commit>`.

## 8. Cherry-picking a commit

Copy **one** commit from another branch onto yours, without merging the whole branch:

```
git checkout main
git checkout -b fix/hotfix-from-develop
git cherry-pick 9f00e5a                   # copies just that commit
git push -u origin fix/hotfix-from-develop
# then open a PR into main
```

**When it's useful:** a bug fix lands in `develop`, but production (`main`) needs it **today**,
before the rest of `develop` is ready to release. Cherry-pick the fix alone into a hotfix branch.
Later, when `develop` is merged into `main`, Git sees the change is already there.

**When not to:** to move lots of commits. That's what merge and rebase are for, and cherry-picking
many commits creates duplicates in the history.

If a cherry-pick conflicts, resolve it like a merge conflict, then `git cherry-pick --continue`.

## 9. Reviewing someone else's pull request

On GitHub: **Pull requests → the PR → Files changed**.

1. **Read the description first.** Does the summary match what the code does? Is there test evidence?
2. **Run it if the change is big:**
   ```
   git fetch origin
   git checkout feature/their-branch
   cd backend
   pytest
   ```
3. **Comment on lines** (click the `+` next to a line). Good comments are specific and actionable:
   - ✅ "`move()` renumbers the whole column on every drop. Fine for small boards; with 1,000 cards in
     a column this is 1,000 UPDATEs. Could we only renumber when two positions collide?"
   - ✅ "This returns 403 for someone else's file, but tasks return 404 so they don't leak that the task
     exists. Should attachments follow the same rule?"
   - ✅ "Missing test: what happens when `before_task_id` is in another project?"
   - ❌ "Looks wrong." / "Don't like this." (not actionable)
4. **Finish the review:** **Review changes →**
   - *Comment*: questions, no decision yet
   - *Request changes*: something must be fixed before merging
   - *Approve*: good to merge
5. Prefer questions over orders ("What do you think about…?"), and say what's good, too.

## 10. What must never be committed

`.gitignore` already blocks these, but check `git status` before every commit:

| Never commit | Why | Where it lives instead |
|---|---|---|
| `.env`, `backend/.env` | Passwords, JWT secret, Prism credentials, Teams webhook URL | Only on each machine |
| `backend/uploads/`, `uploads/` | Users' files | File storage / Docker volume |
| `*.db`, `*.sqlite` | Local databases | Recreated by migrations |
| `node_modules/`, `.venv/` | Installed packages | Reinstalled from `package.json` / `requirements.txt` |

Committed a secret by accident? Removing it in a new commit is **not enough**: it's still in the history.
**Change the password / regenerate the key or webhook first**, then clean the history.

## 11. Quick reference

| I want to… | Command |
|---|---|
| See branches | `git branch -a` |
| Create and switch | `git checkout -b feature/x` (or `git switch -c feature/x`) |
| Switch | `git checkout develop` (or `git switch develop`) |
| Get latest from GitHub | `git fetch origin` then `git pull` |
| Bring develop into my branch | `git merge origin/develop` or `git rebase origin/develop` |
| Undo a pushed commit | `git revert <sha>` |
| Copy one commit | `git cherry-pick <sha>` |
| Throw away uncommitted changes to a file | `git restore path/to/file` |
| Unstage a file | `git restore --staged path/to/file` |
| See history as a graph | `git log --oneline --graph --all` |
| Delete a merged branch | `git branch -d feature/x` and `git push origin --delete feature/x` |
