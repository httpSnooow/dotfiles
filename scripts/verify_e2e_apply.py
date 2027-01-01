import sys

if __package__:
    from .verification import verify_e2e_apply as implementation
else:
    from verification import verify_e2e_apply as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
