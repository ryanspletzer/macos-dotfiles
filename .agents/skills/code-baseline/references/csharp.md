# C\#

## Project setup

- Target the current LTS (`net10.0`).
- Every project sets `<Nullable>enable</Nullable>` and `<ImplicitUsings>enable</ImplicitUsings>`.
- Use the `.slnx` solution format.
- Layout is `src/<Project>/` and `tests/<Project>.Tests/`.

## Checks

- Format with `dotnet format`; CI runs `dotnet format --verify-no-changes`.
- Tests are xunit, run with `dotnet test`.
- Code that ships (anything beyond practice or sample repos) also sets
  `<TreatWarningsAsErrors>true</TreatWarningsAsErrors>`.
