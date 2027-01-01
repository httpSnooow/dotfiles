import sys

if __package__:
    from .palette import palette_lib as implementation
else:
    from palette import palette_lib as implementation

sys.modules[__name__] = implementation
