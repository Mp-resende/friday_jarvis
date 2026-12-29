---
description: "Stage all changes, generate a Conventional Commit message from the diff, commit, and push to the remote branch."
argument-hint: "Optional: scope or extra context for the commit message (e.g. 'feat(media): ...')"
agent: "agent"
tools: ["run_in_terminal"]
---

Perform a git commit and push for the friday_jarvis project. Follow these steps exactly:

## 1. Check git status

Run:
```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" status --short
```

If the output says `fatal: not a git repository`, initialize git first:
```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" init
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" remote add origin https://github.com/ruxakK/friday_jarvis.git
```

## 2. Review the diff

Run:
```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" diff --stat HEAD
```

If no HEAD yet (fresh repo), run:
```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" diff --stat
```

Read the output to understand what changed.

## 3. Stage all changes

```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" add -A
```

> Note: `.env` is typically gitignored. If it is not, warn the user before staging — it contains secrets.

## 4. Generate a Conventional Commit message

Based on the diff, write a commit message following the [Conventional Commits](https://www.conventionalcommits.org/) format:

```
<type>(<scope>): <short summary>

[optional body: bullet-list of main changes]
```

Types: `feat`, `fix`, `refactor`, `docs`, `chore`, `style`, `test`, `perf`

Examples scopes: `agent`, `tools/media`, `tools/memory`, `dashboard`, `gui`, `telegram`, `scheduler`

If the user provided an argument `$input`, use it as context or as the full message.

## 5. Commit

```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" commit -m "<generated message>"
```

Show the commit message to the user before running.

## 6. Push

```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" push origin main
```

If the push is rejected because there is no upstream, run:
```
git -C "C:\Users\Usuario\Desktop\Programação\friday_jarvis" push --set-upstream origin main
```

## 7. Confirm

Report the commit hash and pushed branch. If any step fails, show the exact error and stop — do not force-push without explicit user confirmation.

---

**Security reminder**: Never commit `.env`, API keys, or tokens. Verify `.gitignore` includes `.env` before the first commit.
