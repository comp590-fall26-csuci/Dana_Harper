# Dependencies, Challenges and Resolutions

Dana Harper — Josh Jacobson — COMP590 Final Project — Mealie

## Target infrastructure

| Role | Machine | Specs |
| --- | --- | --- |
| Development and CI runner | Debian 13 in VirtualBox | 5 GB RAM, 86 GB disk |
| Gitea forge | DigitalOcean droplet, Debian | 1 GB RAM, 25 GB disk |
| Feature development | Ubuntu under WSL2 on the host laptop | — |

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

# Task 3 — development environment and feature delivery

The feature is **MacroCalc**, a nutrition calculator: it reads a recipe's
ingredient list, finds matching foods in USDA FoodData Central, asks the user to
confirm each match and its weight, and writes per-serving totals into the
nutrition fields Mealie already has.

## Dependencies

**External service:**

| Component | Role | Notes |
| --- | --- | --- |
| USDA FoodData Central API | Nutrient data | Free key from `api.data.gov/signup`, 1,000 requests/hour. Data is CC0 public domain, so there are no caching or redistribution terms to honour. |
| `USDA_API_KEY` | Configuration | Read from `.env`. Both endpoints return HTTP 501 when it is unset, so an operator who has not configured it gets a clear answer rather than a 500. |

**Python packages:** none added. `httpx` (0.29.0) and `rapidfuzz` (3.14.6) were
already Mealie dependencies, which is why they were chosen over `requests` and
`fuzzywuzzy`.

**System packages (Ubuntu/WSL2), needed again on a second machine:**
`build-essential`, `pkg-config`, `libldap2-dev`, `libsasl2-dev`, `libssl-dev`,
`libffi-dev`.

## Challenges and resolutions

| Challenge | Cause | Resolution |
| --- | --- | --- |
| `uv sync` failed building `python-ldap` on a second machine | There is no Python 3.14 wheel for `python-ldap`, so it compiles from source and needs OpenLDAP headers. The compile stops at `fatal error: lber.h: No such file or directory` | Installed `libldap2-dev`, `libsasl2-dev`, `libssl-dev`. The same undocumented dependency as Task 1, hit a second time on a second machine — which is the argument for containerising the environment rather than documenting the fix. |
| Toolchain missing entirely on the development machine | Mealie's guide says to run `mise run setup`, which presumes `mise` is already installed. Nothing in the documentation says to bootstrap it | Installed mise from the upstream script, then `mise install` to read the project's own pins. |
| No single command starts the application | This version has no combined `dev` task; `mise run py` and `mise run ui` are separate long-running processes | Ran them in two terminals. A reproducible dev environment should start both with one command, which is what the Docker Compose environment addresses. |
| New test file reported "collected 0 items" and passed | Mealie sets `python_classes = '*Tests'` in `pyproject.toml`, inverting pytest's default of `Test*`. Classes named the conventional way are imported without error and silently collected as nothing | Renamed the test classes to `*Tests`. A test suite that passes because it ran nothing is worse than one that fails. |
| `mypy` rejected code that `ruff` and `pytest` accepted | Mealie type-checks 496 files in strict mode. A list comprehension filtering `None` does not narrow the type, and `get_parser` takes a `RegisteredParser` enum rather than the string `"nlp"` | Built the list with an explicit loop and imported the enum. Both were real defects that the local gate caught before the runner ever saw them. |
| Adding types would have rewritten a generated file | `frontend/app/lib/api/types/recipe.ts` is generated from the Pydantic models by `mise run dev:generate`. Regenerating it for four new interfaces would have produced a diff too large to review | Declared the four interfaces by hand in a separate module and documented the tradeoff. See scoping decisions below. |
| Could not find the translation file | Keys live in `frontend/app/lang/messages/`, while `frontend/app/lang/locales/` holds locale metadata — the directory named `locales` is not the one with the strings | Added the new keys to `lang/messages/en-US.json` only. Upstream treats English as the source language and routes other locales through Weblate. |
| Application styling degraded mid-session | Two frontend dev servers were running against port 3000, one started before the day's edits, so some requests were answered with stale assets. Clearing `.nuxt` under a running server then blanked the page | `pkill -f nuxt`, clear `.nuxt` and the Vite cache with the server stopped, start exactly one. Verified with `pgrep -af node`. |
| Values unreadable in the nutrition card | Vuetify's number inputs draw stepper arrows over the value, and Mealie's unit strings are spelled out — "milligrams" is wider than the column | Hid the steppers, abbreviated units to `kcal`/`g`/`mg` within this card only, and restyled the read-only list to match the edit layout. The shared unit strings were left alone because they appear elsewhere. |
| The playbook succeeded on a bare host but failed when run again | `swapon` was guarded by looking for the word "already" in stderr, which util-linux never emits; the real message is "Device or resource busy" | Replaced the error-string guard with a state check: query `swapon --show` first and skip the task when the swapfile is already active. |
| A task reported a change on every run | The ufw default-policy task tested `ufw status`, whose output does not include the default policy at all, so the condition could never match | Changed the check to `ufw status verbose` and guarded on `Default: deny (incoming)`. |

## Known limitations

Stated here rather than left to be discovered:

- **Volume units can cause error, each item and quantity requires confirmation:** USDA's search
  response omits the `foodPortions` table that maps "1 cup" to a gram weight, so amount entered
  is not automatically converted. For some foods, when a volume is entered the USDA search cannot
  find the food: 1 cup of onions, and "food not found" but change to 240 g onions, and it is found.
  For each ingredient the response sends back the 5 closest matches, the user must select food and
  enter amount a second time. 
- **Ingredients must be saved before they can be calculated.** The calculator
  reads each ingredient's `display` string, which the server generates. Newly
  typed, unsaved ingredients have no such string and are skipped.
- **Coverage is reported, never assumed.** Any ingredient without a match is
  listed by name and excluded from the totals rather than counted as zero, so a
  partial result cannot masquerade as a complete one.

---

# Scoping decisions

These were choices, not obstacles, and each is defensible:

- **Tests run against SQLite only.** Mealie's own CI runs a sqlite/postgres matrix. A host-mode runner cannot provide `services:` containers, so we dropped the matrix rather than switch the runner to Docker execution.
- **Unit tests only in CI.** The integration and multitenant suites run against a live application and take far longer than is useful per-PR. In a production setup these would run nightly.
- **Backups disabled on the VPS.** The playbook is the backup: the forge rebuilds from nothing in roughly twenty minutes.
- **The feature is stateless and adds no migration.** Both endpoints compute and return; nothing is written to the database. The frontend merges the totals into the recipe's existing nutrition fields and saves through the normal recipe update. A feature that needs no schema change is a feature that cannot corrupt a schema.
- **Calculated values merge rather than replace.** A field the calculator could not determine is left as it was, so a lookup cannot erase a figure the user typed by hand.
- **API types were hand-written rather than generated.** Running the code generator would have rewritten a 660-line generated file to add four interfaces. The hand-written module mirrors the Pydantic models exactly and keeps the diff reviewable. The tradeoff is that the two can drift, which a generated file would prevent.
- **English translations only.** New UI strings were added to `en-US.json` alone, matching upstream's practice of treating English as the source and delegating other languages to Weblate.
