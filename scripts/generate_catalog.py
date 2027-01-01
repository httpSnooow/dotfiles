import sys

if __package__:
    from .bootstrap import generate_catalog as implementation
else:
    from bootstrap import generate_catalog as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
