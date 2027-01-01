import sys

if __package__:
    from .desktop import render_lockscreen_wallpaper as implementation
else:
    from desktop import render_lockscreen_wallpaper as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
