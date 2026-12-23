---
name: devcontainer
description: >-
  Run Claude Code for a repo inside an isolated container (egress firewall,
  no host credentials), and add a committed devcontainer config to a repo.
  Use when asked to sandbox or containerize agent work, add a .devcontainer,
  or change the base image or its firewall.
---

# Devcontainer

The container edits, builds, and tests.
The host reviews, signs, commits, and pushes;
no signing key, SSH key, or GitHub token enters the container.

## Pieces

| Piece | Where |
| ----- | ----- |
| Base image (Dockerfile, firewall, allowlist) | `~/git/claude-devcontainer`; its `README.md` lists the limits |
| Launcher | `scripts/claude-box` |
| Config template | `assets/devcontainer.json` |
| Scaffold for a committed config | `scripts/scaffold_devcontainer.py` |

## Which repos get what

| Repo | Gets |
| ---- | ---- |
| Most repos, and every fork or clone of another owner's repo | Nothing committed; `claude-box` uses the template |
| A repo Ryan owns with a real toolchain to pin | A committed `.devcontainer/devcontainer.json` from the scaffold |
| `~` and `dev-machine-setup` | No container; they configure the host, so use the native `/sandbox` |

## Running a session

From anywhere inside the repo (Ryan's shells alias the launcher as `claude-box`):

```bash
~/.agents/skills/devcontainer/scripts/claude-box            # start if needed, run claude
~/.agents/skills/devcontainer/scripts/claude-box shell      # a shell instead
~/.agents/skills/devcontainer/scripts/claude-box firewall   # refresh allowed addresses
~/.agents/skills/devcontainer/scripts/claude-box rebuild    # after the config or image changed
~/.agents/skills/devcontainer/scripts/claude-box down       # remove the container
```

The launcher takes the repo's own config, or the template when there is none,
and merges a personal layer on top without writing to the repo:
`~/.agents` (instructions, hooks, skills), the plugin skills, and the derived Claude settings, all read-only,
one shared sign-in volume, and read-only `.git/hooks` and `.git/config`.
It refuses to run in `~`, in a worktree, or against a config that builds its own image.

## Plugin skills

The container installs no plugins.
The launcher mounts the host's installed copies of the `ryanspletzer` marketplace's plugins
(`~/.claude/plugins/cache/ryanspletzer`) read-only at `/opt/claude-box/plugins`,
and `scripts/render-settings` sets `CLAUDE_CODE_PLUGIN_DIRS` in the container's settings
to the installed version of each plugin that the host has enabled.
Claude Code loads them in place as `<plugin>@inline`,
so a session has the same skills at the same commits as the host (`house-baseline:house-rules` and the rest),
with no marketplace, no network, and no plugin cache to write.

- Update plugins on the host; the next `claude-box` run picks up the new versions without a rebuild.
- A container created before the mount existed needs one `claude-box rebuild`.
- Plugins from other marketplaces are not passed through.
- Skills that call `gh` or push (`open-pr` with `--apply`, `merge`) stop at the missing credentials, by design;
  dry runs and the offline checks work.

## Adding a committed config

The scaffold is deterministic and dry-run by default.
Run it, read the plan, then re-run with `--apply`:

```bash
uv run --script ~/.agents/skills/devcontainer/scripts/scaffold_devcontainer.py --path <repo>
```

It never overwrites an existing devcontainer config.
Commit the result in its own pull request.

A committed config must keep these, or the isolation is gone:

- `remoteUser` is `node`, and no feature grants passwordless `sudo` (`common-utils` does).
- `runArgs` adds only `NET_ADMIN` and `NET_RAW`.
- `postStartCommand` runs `sudo /usr/local/bin/init-firewall.sh`, with `waitFor` set to it.

To allow extra domains for one repo, bind-mount a read-only `*.txt` file into `/etc/claude-firewall/`.

## Changing the image

Edit under `~/git/claude-devcontainer/image`, then run `make check` there.
`make build` tags `ghcr.io/ryanspletzer/claude-devcontainer:latest` locally, for trying a change.
Publishing is a release: a signed `vMAJOR.MINOR.PATCH` tag on `main` runs that repo's `release.yml`,
which pushes the image to GHCR as the version and `latest`.
Claude Code inside the container updates only when the image is rebuilt and released.
After a release, `docker pull` the new `latest` and run `claude-box rebuild` in each repo.
