import sys

if __package__:
    from .media import generate_assets as implementation
else:
    from media import generate_assets as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
