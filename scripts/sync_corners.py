import sys

if __package__:
    from .palette import sync_corners as implementation
else:
    from palette import sync_corners as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
