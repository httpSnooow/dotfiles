import sys

if __package__:
    from .desktop import yasb_bar as implementation
else:
    from desktop import yasb_bar as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
