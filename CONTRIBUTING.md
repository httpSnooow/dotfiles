# Contributing to `httpSnooow/dotfiles`

Thanks for your interest in contributing! Whether you want to add a new color palette, improve a native GlazeWM helper, or tighten Windows 11 compatibility, pull requests and discussions are welcome.

## Development Workflow

1. **Fork and clone** the repository (or initialize via `chezmoi`):
   ```powershell
   git clone https://github.com/<your-user>/dotfiles.git
   cd dotfiles
   ```
2. **Install Python dev tools** (pinned in [`pyproject.toml`](./pyproject.toml)) and enable the local `gitleaks` pre-commit hook:
   ```powershell
   python -m pip install -e ".[dev]"
   just setup-hooks
   ```
3. **Run the full verification suite** before opening a PR:
   ```powershell
   just check   # palette parity, pytest, 15 C# test suites, templates, E2E apply & gitleaks
   just lint    # ruff check
   just lint-ps # PSScriptAnalyzer
   ```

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
- **Keep colors synced through `palette.yaml`:** if you add or remove color literals in a palette-managed file, run `python scripts/sync_palette.py --respec <rel_path>`.
- **Follow Conventional Commits** (`feat(...)`, `fix(...)`, `docs(...)`, `refactor(...)`, `test(...)`, `chore(...)`).
- See [`docs/architecture.md`](./docs/architecture.md) for the full architecture overview.

## Questions & Show-and-Tell

For setup help, customization ideas, or sharing your own screenshots/palettes, use **[GitHub Discussions](https://github.com/httpSnooow/dotfiles/discussions)** instead of opening an Issue.
