# Task runner for httpSnooow/dotfiles (Windows 11 + chezmoi)
set windows-shell := ["pwsh", "-NoLogo", "-NoProfile", "-Command"]

default:
    @just --list

# Run full local verification suite (palette parity, Python tests, C# tests, templates, E2E apply, secrets)
check: palette-check catalog-check test test-cs templates e2e secrets

# Verify component ownership and generated application catalog
catalog-check:
    python scripts/generate_catalog.py --check

# Verify palette single-source-of-truth parity without modifying files
palette-check:
    python scripts/sync_palette.py --check

# Run all Python pytest suites
test:
    pytest -q

# Compile and run all C# daemon/helper unit test suites
test-cs:
    python scripts/run_csharp_tests.py

# Lint Python scripts and tests with ruff (if installed)
lint:
    ruff check scripts/ tests/

# Lint PowerShell scripts with PSScriptAnalyzer
lint-ps:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/lint_powershell.ps1

# Verify all chezmoi templates parse and render without errors
templates:
    python scripts/verify_templates.py

# Verify E2E chezmoi apply (fork & opt-in modes) and bootstrap.ps1 -DryRun
e2e:
    python scripts/verify_e2e_apply.py

# Scan repository for accidental secrets with gitleaks
secrets:
    gitleaks dir . --config .gitleaks.toml --redact --no-banner

# Configure local Git pre-commit hook (.githooks/pre-commit -> gitleaks)
setup-hooks:
    git config core.hooksPath .githooks

# Show safe 3-way dotfiles status (filtering local palette/corner overlays)
status:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/dotfiles-sync.ps1 -Action Status

# Apply dotfiles cleanly to $HOME and re-apply local runtime overlays
apply:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/dotfiles-sync.ps1 -Action Apply

# Run live runtime health diagnostics (daemons, LIFO order, ACLs, RAM, SSH signing)
doctor:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/dots-doctor.ps1

# Regenerate README dark/light SVG assets & social preview PNG from active palette.yaml
assets:
    python scripts/generate_assets.py

# Capture all showcase screenshots automatically & refresh social preview PNG
screenshots:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/media/capture-showcase.ps1 -Shot all -AutoStage -RefreshAssets

# Publish local assets/screenshots/*.webp to the orphan `media` branch (keeps `main` lean)
publish-media:
    python scripts/media/publish_media.py --push

# Record a 20s GitHub-ready MP4 demo (guided free recording)
record:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/media/record-showcase.ps1 -Preset free -DurationSeconds 20 -OpenFolder

# Record a hands-free choreographed MP4 demo (tiling + palette switcher + hyprexpo + control center)
record-demo:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/media/record-showcase.ps1 -Preset demo -AutoStage -OpenFolder

# Record an automated live palette-switching MP4 reel (dark -> dawn light -> presets -> restore)
record-palettes:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/media/record-showcase.ps1 -Preset palette-reel -AutoStage -OpenFolder
