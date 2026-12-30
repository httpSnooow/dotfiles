# Task runner for httpSnooow/dotfiles (Windows 11 + chezmoi)
set windows-shell := ["pwsh", "-NoLogo", "-NoProfile", "-Command"]

default:
    @just --list

# Run full local verification suite (palette parity, Python tests, C# tests, templates, secrets)
check: palette-check test test-cs templates secrets

# Verify palette single-source-of-truth parity without modifying files
palette-check:
    python scripts/sync_palette.py --check

# Run all Python pytest suites
test:
    pytest -q

# Compile and run all C# daemon/helper unit test suites
test-cs:
    python scripts/run_csharp_tests.py

# Lint Python scripts with ruff (if installed)
lint:
    ruff check scripts/

# Verify all chezmoi templates parse and render without errors
templates:
    python scripts/verify_templates.py

# Scan repository for accidental secrets with gitleaks
secrets:
    gitleaks dir . --config .gitleaks.toml --redact --no-banner

# Show safe 3-way dotfiles status (filtering local palette/corner overlays)
status:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/dotfiles-sync.ps1 -Action Status

# Apply dotfiles cleanly to $HOME and re-apply local runtime overlays
apply:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/dotfiles-sync.ps1 -Action Apply

# Run live runtime health diagnostics (daemons, LIFO order, ACLs, RAM, SSH signing)
doctor:
    pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/dots-doctor.ps1

# Regenerate README dark/light SVG assets from active palette.yaml
assets:
    python scripts/generate_assets.py
