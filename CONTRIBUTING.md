# Contributing to `httpSnooow/dotfiles`

Thanks for your interest in contributing! Whether you want to add a new color palette, improve a native GlazeWM helper, or tighten Windows 11 compatibility, pull requests and discussions are welcome.

## Development Workflow

1. **Fork and clone** the repository (or initialize via `chezmoi`):
   ```powershell
   git clone https://github.com/<your-user>/dotfiles.git
   cd dotfiles
   ```
2. **Install the locked development tools** in a Python 3.12 virtual environment and enable the local `gitleaks` pre-commit hook.
   ```powershell
   python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.txt
   just setup-hooks
   ```
3. **Run the full verification suite** before opening a PR:
   ```powershell
   just check   # palette parity, pytest, 15 C# test suites, templates, E2E apply & gitleaks
   just lint    # ruff check
   just lint-ps # PSScriptAnalyzer
   ```

## Maintaining selective installs

Start with the [fork guide](./docs/fork-and-customize.md). Each new managed target or package must have one owner in [components.json](./home/.chezmoitemplates/components.json). Regenerate the [application catalog](./docs/applications.md) with `python scripts/generate_catalog.py` and run `just catalog-check`. Exercise both the smallest selection that includes the change and one that excludes it.

## Refreshing dependency versions

Keep supported Python ranges in [pyproject.toml](./pyproject.toml). After changing them, regenerate [requirements-dev.txt](./requirements-dev.txt) with the command in its header. Add `--upgrade` for an intentional refresh. Run the locked install above in a fresh environment and check both CI platforms.

When the Scoop or WinGet inventory changes, update [windows.lock.json](./home/dot_config/packages/windows.lock.json) in the same commit. Match each Scoop entry by `bucket/name` and each WinGet entry by its exact ID. Verify the selected versions against the upstream manifests and exercise both profiles. CI tool versions are managed separately in [ci.yml](./.github/workflows/ci.yml).

## Adding a New Color Palette (Great First PR!)

1. Duplicate any preset YAML in [`home/dot_config/colors/palettes/`](./home/dot_config/colors/palettes/) and define the 6 `base` + 6 `accent` hex tokens.
2. Test it live out-of-git on your machine:
   ```powershell
   python scripts/sync_palette.py --set <your-palette> --apply-runtime
   ```
3. Verify parity across all ~50 managed targets:
   ```powershell
   just check
   ```
4. Include a screenshot of your palette in the PR description.

## Architectural Rules

- **Never commit secrets or personal machine paths** (`.githooks/pre-commit` and CI run `gitleaks`).
- **Keep `home/` declarative:** compilable C#/C daemon sources and unit tests belong under `tools/glzr/<project>/` (`src/`, `tests/`, `build.ps1`), not inside `home/`.
- Register native projects in [components.json](./tools/glzr/components.json). Run `pytest -q tests/glzr` to check outputs, module registration and hook rendering, then `just test-cs` to compile and run the suites.
- Group related tests under `tests/<domain>/test_<behavior>.py`. Use descriptive names, leaving roadmap numbers in planning documents. Follow the [domain map](./docs/architecture.md#maintenance-by-domain). Use `snake_case.py` and `kebab-case.ps1` for new commands. Preserve existing names, parameters, exit codes and Python imports when moving implementations. Check hook hashes and release checksums when files move.
- **Keep colors synced through `palette.yaml`:** if you add or remove color literals in a palette-managed file, run `python scripts/sync_palette.py --respec <rel_path>`.
- **Follow Conventional Commits** (`feat(...)`, `fix(...)`, `docs(...)`, `refactor(...)`, `test(...)`, `chore(...)`).
- See [`docs/architecture.md`](./docs/architecture.md) for the full architecture overview.

## Questions & Show-and-Tell

For setup help, customization ideas, or sharing your own screenshots/palettes, use **[GitHub Discussions](https://github.com/httpSnooow/dotfiles/discussions)** instead of opening an Issue.
