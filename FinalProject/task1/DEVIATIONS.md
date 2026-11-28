# Task 1 — Deviations from Mealie's documentation

Target infrastructure: Debian 13 in VirtualBox, 86 GB disk, no container runtime
for the build. Mealie 3.31.0, branch `mealie-next`.

## Chose the non-container path

Mealie's developer guide leads with VS Code Dev Containers and treats a local
setup as the alternative. We built locally, because the Debian VM is the
environment the rest of the project targets and we wanted the build to exercise
it directly. Everything below follows from that choice.

## Tooling not available from Debian's repositories

`mise` is not packaged for Debian, so it was installed from the upstream script
rather than `apt`. Node 26, pnpm 12.22.0 and uv 0.13.9 likewise come from `mise`
rather than Debian's packages, which are several major versions behind what
`mise.toml` pins.

## Undocumented system dependencies

The local-setup instructions do not list the C headers the Python LDAP
dependency needs. Installing `build-essential`, `libsasl2-dev`, `libldap2-dev`
and `libssl-dev` was required before `mise run setup` would complete. These
appear in Mealie's own CI workflow but not in the developer guide.

`curl` is also absent from a minimal Debian install and had to be added.

## Default branch

Development happens on `mealie-next`, not `main`. Cloning without specifying a
branch lands on it, but the distinction matters for CI triggers and for PR targets.
## Port collision with existing infrastructure

Mealie's frontend dev server binds port 3000, which our Gitea instance from a
previous lab already held and reclaimed on every boot. Gitea was moved to 3001
rather than moving Mealie, since Mealie's `BASE_URL` default assumes 3000 and
changing it would mean fighting the project's defaults.

## Default credentials

Mealie seeds an administrator account on first start
(`changeme@example.com` / `MyPassword`) rather than presenting a setup wizard.
Its own About page flags this until the account is changed. We created a real
account and removed the default.

# Findings while building the pipeline

## The project defends itself locally

`mise run setup` installs pre-commit hooks (`uv run pre-commit install`). When
we tried to commit a deliberate lint error to demonstrate the CI gate, the
`ruff check` hook auto-fixed the unused import and aborted the commit — the
error never reached a commit at all.

Producing the demonstration required `git commit --no-verify` to bypass the
hook. That turned out to be a better illustration than the one we planned:
pre-commit catches the problem on the developer's machine, and CI catches it on
the server for the case where a developer skips the hooks. Local hooks are
advisory because they can be bypassed with one flag; the branch protection rule
is the enforcement.
