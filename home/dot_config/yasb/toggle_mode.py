from pathlib import Path

ROOT = Path(__file__).parent


def toggle(path: Path) -> None:
    minimal = (ROOT / "minimal.css").read_bytes()
    compact = path.exists() and bool(path.read_bytes().strip())
    path.write_bytes(b"\n" if compact else minimal)


if __name__ == "__main__":
    toggle(ROOT / "mode.css")
