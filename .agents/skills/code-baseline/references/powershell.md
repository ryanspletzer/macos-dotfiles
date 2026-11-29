# PowerShell

Style (naming, function structure, error handling, output) comes from the `powershell-style` skill.
Module management (PSResourceGet only) is in `~/.agents/AGENTS.md`.
This file covers only what a repo must set up.

## Scripts and modules

- Every script starts with `#Requires -Version` (7.0 unless it must run on Windows PowerShell 5.1),
  plus `#Requires -Modules` for anything it imports.
- Scripts set `Set-StrictMode -Version Latest` and `$ErrorActionPreference = 'Stop'`.
- Reusable functions and aliases go in a module (`.psm1` with a `.psd1` manifest), not in a profile script.
- Function names use approved verbs.

## Checks

- PSScriptAnalyzer must pass, using the repo's `PSScriptAnalyzerSettings.psd1`:
  `Invoke-ScriptAnalyzer -Path . -Recurse -Settings PSScriptAnalyzerSettings.psd1`.
- Tests are Pester 5 files named `*.Tests.ps1`, run with `Invoke-Pester`.
- A repo with a single helper script needs the analyzer but not tests.
- CI installs both with `Install-PSResource`.
