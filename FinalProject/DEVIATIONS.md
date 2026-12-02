# Dependencies, Challenges and Resolutions

Dana Harper — COMP590 Final Project — Mealie

## Target infrastructure

| Role | Machine | Specs |
| --- | --- | --- |
| Development and CI runner | Debian 13 in VirtualBox | 5 GB RAM, 86 GB disk |
| Gitea forge | DigitalOcean droplet, Debian | 1 GB RAM, 25 GB disk |

Mealie 3.31.0, branch `mealie-next`.

---

# Task 1 — build and run from source

## Dependencies

**System packages (Debian):**

| Package | Why it is needed |
| --- | --- |
| `git` | Clone the source |
| `curl` | Fetch the mise installer; absent from a minimal Debian install |
| `build-essential` | C compiler for Python packages with native extensions |
| `libsasl2-dev`, `libldap2-dev`, `libssl-dev` | Required to compile Mealie's Python LDAP dependency |

**Toolchain**, installed by `mise` from the versions pinned in the project's `mise.toml`:

| Tool | Version | Role |
| --- | --- | --- |
| Python | 3.14.10 | Backend runtime |
| Node | 26 | Frontend runtime |
| pnpm | 12.22.0 | Frontend package manager |
| uv | 0.13.9 | Python package manager and lockfile tool |

**Not available from Debian's repositories:** `mise` itself, installed from the upstream script.

## Challenges and resolutions

| Challenge | Cause | Resolution |
| --- | --- | --- |
| Documentation assumes VS Code Dev Containers | Their developer guide leads with the container path and treats local setup as secondary | Built locally anyway, since the VM is the environment the rest of the project targets. Accepted that undocumented system dependencies became ours to find. |
| `mise run setup` failed compiling a Python package | The local-setup instructions omit the C headers the LDAP dependency needs | Installed `libsasl2-dev`, `libldap2-dev`, `libssl-dev`. These appear in Mealie's own CI workflow but not in the developer guide. |
| `curl: command not found` | Minimal Debian ships without it | `apt install curl`. Noted as a reminder that "assume curl exists" is itself a portability bug. |
| Tool versions far behind what the project pins | Debian packages Node and pnpm several major versions back | Used `mise` so versions come from `mise.toml`, giving one source of truth shared with CI. |
| Cloned the wrong branch initially | Development happens on `mealie-next`, not `main` | Checked out `mealie-next`. This also determines CI trigger branches and PR targets. |
| Frontend would not bind port 3000 | A Gitea instance from an earlier lab held the port and reclaimed it on every boot | Moved Gitea to 3001 rather than Mealie. Mealie's `BASE_URL` default assumes 3000, so changing it would mean fighting the project's defaults. |
| Two Nuxt dev servers refused to start | An earlier instance survived Ctrl+C and held a lockfile | `pkill -f "nuxt dev"` before restarting. |
| Default administrator account | Mealie seeds `changeme@example.com` on first start rather than running a setup wizard | Signed in with it, created a real account, and changed the default. Mealie's own About page flags this until resolved. |

---

# Task 2 — CI/CD pipeline

## Dependencies

**Gitea forge (VPS):**

| Component | Version | Role |
| --- | --- | --- |
| Gitea | 28.3.0 | Git forge and Actions server |
| SQLite3 | — | Database backend |
| Caddy | latest | Reverse proxy with automatic Let's Encrypt TLS |
| ufw | — | Host firewall |

**CI runner (VM):**

| Component | Version | Role |
| --- | --- | --- |
| Gitea Runner | 5.2.0 | Executes Actions jobs |
| Node (system) | Debian package | Required by the runner itself to execute JavaScript actions |
| mise toolchain | per `mise.toml` | The versions the build actually uses |
| `build-essential` and the LDAP headers | — | Same reason as Task 1; the runner compiles the same dependencies |

**Control host:** Ansible, run from the VM against both machines.

## Challenges and resolutions

| Challenge | Cause | Resolution |
| --- | --- | --- |
| Gitea logged an error on every start | Gitea 28 no longer accepts a full URL for `DEFAULT_ACTIONS_URL` | Changed the value to the keyword `github`. Gitea had been falling back correctly, so the service worked while the config was wrong — found by reading `journalctl` after a restart. |
| Every CI job failed immediately | The runner host had no `uv` or `pnpm`; the toolchain was installed for the human user, not the service account | Added the toolchain to the Ansible playbook so the CI host is provisioned rather than hand-configured. |
| Toolchain installed but still not found | Debian's default `.bashrc` returns early for non-interactive shells, so the `mise activate` line never ran for a service account | Set `PATH` in a systemd drop-in for the runner service. Shell rc files are the wrong mechanism for a daemon. |
| Runner saturated by jobs we did not write | Migrating the mirror imported eighteen upstream GitHub workflows, which queued runs against every migrated commit on a `capacity: 1` runner | Removed `.github/workflows` from the mirror and documented why: a mirror running its own pipeline should not inherit the upstream's platform-specific automation. |
| Branch protection offered checks that could never pass | Status check contexts outlive the workflows that created them, so the dropdown listed twenty-five dead upstream contexts | Selected only our own `CI /` contexts. Requiring a dead one deadlocks the branch with no error explaining why. |
| Merge still blocked after a green run | We required both the `(push)` and `(pull_request)` variants of each check; a pull request only ever reports the latter | Required only the `(pull_request)` contexts. Direct pushes to a protected branch are blocked anyway, so gating push events is redundant. |
| Could not commit a deliberate lint error to demonstrate the gate | `mise run setup` installs pre-commit hooks; `ruff` auto-fixed the import and aborted the commit | Used `git commit --no-verify`. This became a better demonstration than planned: pre-commit is advisory because it can be bypassed, and the branch protection rule is the actual enforcement. |
| Ansible could not reach the VPS | The host key was accepted for the IP address but Ansible connected by hostname, a separate `known_hosts` entry, with no way to prompt | Connected once by hostname to accept the key. |
| One playbook could not describe the system | Gitea moved to a public VPS while the runner stayed on the VM — two hosts, two roles | Restructured into two plays against two inventory groups. The runner connects outward to the forge, so no inbound access to the VM is required. |
| Credentials in plaintext in a file bound for a public repository | The playbook creates accounts and therefore holds passwords | Moved them into an `ansible-vault` encrypted `group_vars` file. Caught before publishing, not after. |
| Git operations risked exhausting a 1 GB VPS | Mealie's history is large and the droplet is small | Added a 2 GB swap file via the playbook rather than paying for a larger instance. |

---

# Scoping decisions

These were choices, not obstacles, and each is defensible:

- **Tests run against SQLite only.** Mealie's own CI runs a sqlite/postgres matrix. A host-mode runner cannot provide `services:` containers, so we dropped the matrix rather than switch the runner to Docker execution.
- **Unit tests only in CI.** The integration and multitenant suites run against a live application and take far longer than is useful per-PR. In a production setup these would run nightly.
- **Backups disabled on the VPS.** The playbook is the backup: the forge rebuilds from nothing in roughly twenty minutes.
