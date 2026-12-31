# ADR 0002: Share GlazeWM project metadata across build and diagnostics

- **Status** Accepted
- **Date** 2026-12-31
- **Scope** [Component catalog](../../tools/glzr/components.json), chezmoi hook 20, daemon compilation, `dots-doctor` and native test discovery

## Context

The build hook kept two project lists and a third list of source dependencies for the host. The daemon build and health check each repeated the module list. A project could pass its own tests yet disappear from deployment or miss a host rebuild.

## Decision

Keep one ordered array in `tools/glzr/components.json`. Each project owns a stable state `key`, a source `dir` and its expected `outputs`. The first output is the default executable. The optional fields describe two independent behaviors.

- `hosted` includes the project's sources in the daemon, contributes its hash to the daemon cache key and adds it to health checks. Preserve module order when moving entries.
- `process`, `args`, `stop` and `launch` control how the hook handles an already running process during rebuild. Workspace Overview runs inside the daemon and has no independent restart. The daemon itself restarts via the watchdog.

The hook renders the build calls and hashes from the catalog. Each build script owns its compiler options. The compiled host registers typed callbacks directly, so the deployed binary can start without reading a checkout. [Contract tests](../../tests/glzr/test_components.py) compare the catalog with the C# registry, compiler outputs and rendered hook. The C# runner checks for unlisted builds and missing suites before compilation.

## Consequences

A new hosted module needs a catalog entry and a native registration. Run `pytest -q tests/glzr` and `just test-cs`, then compile `tools/glzr/daemon/build.ps1` with a temporary `-OutDir` to exercise all hosted sources together. Keep existing keys stable so a directory reorganization preserves the local build cache.

Directory discovery alone cannot describe restart behavior or secondary executables. Generating C# callback bindings would add a compiler input and a generation step. Revisit that choice if native registration begins to change frequently.
