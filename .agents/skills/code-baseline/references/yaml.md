# YAML

- Indent with two spaces; never tabs.
- Must pass yamllint with the repo's `.yamllint`.
  The house config extends `relaxed` and disables `line-length`:
  it checks validity (syntax, duplicate keys), not style.
- Quote strings that YAML would otherwise retype: `"on"`, `"yes"`, `"no"`, version numbers like `"3.10"`.
- GitHub Actions workflows must also pass actionlint;
  the hardening rules for them are in `~/.agents/AGENTS.md`.
- Ansible content must pass `ansible-lint`.
