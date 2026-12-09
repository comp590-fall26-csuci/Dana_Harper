# COMP590 DevOps Final Project — Mealie

**Dana Harper and Josh Jacobson** · CSUCI M.S. Computer Science · Fall 2026

We took [Mealie](https://github.com/mealie-recipes/mealie) 3.31.0 — a self-hosted recipe
manager with a Python FastAPI backend and a Vue 3 / Nuxt 4 frontend — built it from
source, mirrored it onto a self-hosted Gitea forge with a working CI/CD pipeline,
provisioned a reproducible development environment with Ansible, and shipped a new feature through that
pipeline to a tagged release.

The feature is **MacroCalc**: a nutrition calculator that reads a recipe's ingredient
list, matches each ingredient against USDA FoodData Central, asks the user to confirm
every match and weight, and writes per-serving totals into the nutrition fields Mealie
already has.

---

## What is here

| Path | Contents |
| --- | --- |
| `DEVIATIONS.md` | Dependencies, challenges and resolutions for every task. The main written deliverable. |
| `ansible/` | The playbook that provisions the Gitea forge and the CI runner from bare machines. |
| `task1/` | asciinema recordings of the source build and first run, plus video of Mealie running. |
| `task2/` | Pipeline screenshots, branch-protection evidence, and a recording of the forge rebuilt from nothing. |
| `task3/` | Feature screenshots, pipeline runs, and the release. |

The application source — including the MacroCalc feature — lives on the self-hosted
Gitea instance rather than here, because the pipeline is part of what was built. This
repository holds the deliverables and the infrastructure that produced them.

---

## The system

```
    Developer laptop (WSL2)            DigitalOcean droplet, 1 GB
    ┌──────────────────────┐           ┌──────────────────────────┐
    │  Mealie source       │   push    │  Caddy  → Let's Encrypt  │
    │  mise toolchain      ├──────────▶│  Gitea 28.3.0  :3001     │
    └──────────────────────┘           │  SQLite · ufw deny-all   │
                                       └────────────┬─────────────┘
                                                    │ runner polls outward
                                       ┌────────────▼─────────────┐
                                       │  Debian VM, 5 GB         │
                                       │  Gitea Runner 5.2.0      │
                                       │  host mode · capacity 1  │
                                       └──────────────────────────┘
```

The runner connects *outward* to the forge, so the build machine needs no inbound
network access. Separating the forge from build capacity is what lets a 1 GB droplet
host a repository whose test suite needs several gigabytes.

---

## Task 1 — Build and run from source

Built on Debian 13 with the toolchain pinned by the project's own `mise.toml`:
Python 3.14.10, Node 26, pnpm 12.22.0, uv 0.13.9.

Mealie's developer guide leads with VS Code Dev Containers and treats local setup as
secondary, so the system dependencies for a local build are undocumented. The ones you
need on a clean Debian or Ubuntu machine:

```bash
sudo apt install -y build-essential pkg-config \
    libldap2-dev libsasl2-dev libssl-dev libffi-dev curl git
```

`python-ldap` has no wheel for Python 3.14 and compiles from source, which is why the
OpenLDAP and SASL headers are required. Without them the build stops at
`fatal error: lber.h: No such file or directory`.

Then:

```bash
curl https://mise.run | sh                                    # mise is not in apt
echo 'eval "$(~/.local/bin/mise activate bash)"' >> ~/.bashrc
exec bash

git clone <mealie remote> mealie && cd mealie
git checkout mealie-next        # development branch; not main
mise install && mise run setup

mise run py      # backend  → :9000    (two terminals; there is no combined task)
mise run ui      # frontend → :3000
```

Recordings: `task1/task1-build.cast`, `task1/task1-run.cast`,
`task1/task1-mealie-running.mp4`.

Play a recording with `asciinema play task1/task1-build.cast` (add `-s 3` to speed it up).

---

## Task 2 — Self-hosted CI/CD

**Forge:** Gitea 28.3.0 on a DigitalOcean droplet, bound to localhost and fronted by
Caddy with automatic Let's Encrypt TLS. Self-registration disabled; accounts created by
the playbook. `ufw` default-deny with SSH and 80/443 open. A 2 GB swap file so a 1 GB
instance survives operations on a large Git history.

**Runner:** Gitea Runner 5.2.0 on the Debian VM, host execution mode, label
`ubuntu-latest:host`.

**Pipeline:** `.gitea/workflows/ci.yml` on the mirror runs two jobs on every pull
request — *Backend Lint and Test* (`uv lock --check`, `ruff check`, `ruff format
--check`, `mypy`, `pytest tests/unit_tests`) and *Frontend Lint and Test* (`pnpm lint
--max-warnings=0`, `pnpm test:ci`).

**Enforcement:** a branch protection rule on `mealie-next` requires both checks before a
merge is allowed. Evidence of a blocked merge and an allowed merge is in `task2/`.

### Reproducing the infrastructure

The playbook provisions both machines from nothing. Credentials live in an
`ansible-vault` encrypted file, so you will need the vault password.

```bash
cd ansible
ansible-playbook -i vps-hosts.ini vps-playbook.yml --ask-vault-pass
```

To target a different host — which is how the rebuild recording was made:

```bash
ansible-playbook -i vps-hosts-rebuild.ini vps-playbook.yml --ask-vault-pass \
  -e gitea_domain=your-host.example.org \
  -e gitea_root_url=https://your-host.example.org/ \
  --limit gitea
```

`--limit gitea` runs only the forge play; omit it to provision the runner as well.

**The playbook is the backup.** No snapshots are taken of the droplet: the forge rebuilds
from a bare machine in about twenty minutes, which `task2/task2-ansible-rebuild.cast`
records end to end. The recording includes a second consecutive run finishing at
`changed=0` — the idempotency claim, demonstrated rather than asserted.

---

## Task 3 — Containerised dev environment and a new feature

### The feature

MacroCalc is deliberately stateless. Two endpoints compute and return; nothing is
written to the database, and there is no migration.

| Endpoint | Purpose |
| --- | --- |
| `POST /api/nutrition/candidates` | Parses each ingredient line and returns candidate USDA foods with a suggested gram weight |
| `POST /api/nutrition/calculate` | Totals the user's confirmed selections, divided by servings |

Backend modules live in `mealie/services/nutrition_services/`: unit resolution, USDA
nutrient-ID mapping, and totalling, each independently unit-tested. The frontend adds a
**Calculate from ingredients** button to the recipe nutrition card, a confirmation
dialog, and a headline totals row. 26 unit tests cover the arithmetic between USDA's
response and Mealie's fields — the place where a quiet mistake produces plausible, wrong
numbers.

Shipped as three pull requests, each through the full pipeline, then tagged and
released as **`v3.31.0-macrocalc.1`**.

### Running the feature

It requires a free API key from [api.data.gov/signup](https://api.data.gov/signup)
(1,000 requests/hour). Put it in `.env` at the repository root:

```
USDA_API_KEY=your_key_here
```

Without it both endpoints return HTTP 501 with an explanatory message rather than
failing obscurely. With it: open a recipe, enable **Show Nutrition Values** in the
recipe's settings, save, then edit and press **Calculate from ingredients**.

### Known limitations

Stated plainly rather than left to be discovered:

- **Volume units often cannot be converted automatically.** USDA's search response omits
  the portion table that maps "1 cup" to a gram weight, so most volume measures ask the
  user to confirm a weight. Mass units convert exactly. Guessing a density would produce
  plausible, wrong numbers — the worst available outcome.
- **Ingredients must be saved before they can be calculated**, because the calculator
  reads each ingredient's server-generated display string.
- **Coverage is reported, never assumed.** An ingredient without a match is listed by
  name and excluded from the totals rather than counted as zero.

---

## What this project actually taught

Every significant problem was an environment or process problem, not a coding problem.
`DEVIATIONS.md` records all of them with causes and resolutions. Three are worth naming
here:

**A quality gate has to live on the server.** We could not commit a deliberate lint error
to demonstrate our pipeline, because the pre-commit hook fixed it first — then
`--no-verify` bypassed the hook in one keystroke. The hook is a developer convenience;
the branch protection rule is the enforcement.

**"It worked" and "it's reproducible" are different claims.** Running the playbook a
second time exposed two defects a first run cannot: an unguarded `swapon`, and a `ufw`
check that tested a command whose output never contained the thing being checked. You
only earn the second claim by running it twice.

**A test suite that passes because it ran nothing is worse than one that fails.** Mealie
sets `python_classes = '*Tests'`, inverting pytest's default. Conventionally named test
classes were imported without error and silently collected as zero tests.
