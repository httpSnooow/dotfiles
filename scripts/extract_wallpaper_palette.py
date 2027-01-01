import sys

if __package__:
    from .palette import extract_wallpaper_palette as implementation
else:
    from palette import extract_wallpaper_palette as implementation

if __name__ == "__main__":
    raise SystemExit(implementation.main())

sys.modules[__name__] = implementation
