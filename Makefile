# Verification targets for the home-folder repo.
#
#   make check    run everything (lint, tests, advisory drift report, secrets)
#   make lint     ruff check and format check on every tracked Python file
#   make test     pytest suites: .checks + agent hook tests
#   make drift    advisory alias/env-var drift report across bash/zsh/fish
#   make editors  Neovim/Emacs/Zed coverage of this repo's VS Code extension list
#                 (not part of check: a gap is a decision, not a failure)
#   make secrets  betterleaks scan of git history (skips if not installed)

PYTEST = uv run --no-project --exclude-newer "3 days" --with pytest pytest
# Pinned so a new ruff release cannot change findings or formatting unasked.
RUFF = uvx --exclude-newer "3 days" ruff@0.17.6
RUFF_CONFIG = --config .checks/ruff.toml

.PHONY: check lint test drift editors secrets

check: lint test drift secrets

# Explicit files, never ".": the repo root is ~.
lint:
	git ls-files -z '*.py' | xargs -0 $(RUFF) check $(RUFF_CONFIG)
	git ls-files -z '*.py' | xargs -0 $(RUFF) format --check $(RUFF_CONFIG)

test:
	$(PYTEST) .checks .agents/hooks/tests

drift:
	python3 .checks/shell_drift_report.py

editors:
	uv run --script .checks/editor_coverage_report.py .

secrets:
	@if command -v betterleaks >/dev/null; then \
		betterleaks git --no-banner; \
	else \
		echo "betterleaks not installed; skipping secrets scan"; \
	fi
