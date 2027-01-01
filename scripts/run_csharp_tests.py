import sys

if __package__:
    from .verification import run_csharp_tests as implementation
else:
    from verification import run_csharp_tests as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
