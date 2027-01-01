import sys

if __package__:
    from .palette import palette_runtime as implementation
else:
    from palette import palette_runtime as implementation

sys.modules[__name__] = implementation
