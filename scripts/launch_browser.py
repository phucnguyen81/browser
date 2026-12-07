import platform
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CHROME_DIR = ROOT / "chrome"
DATA_DIR = ROOT / "chrome_data"


def executable_name(system):
    if system == "Windows":
        return "chrome.exe"
    if system == "Linux":
        return "chrome"
    raise RuntimeError(f"Unsupported platform: {system}; use Windows or Linux.")


def launch():
    executable = CHROME_DIR / executable_name(platform.system())
    if not executable.is_file():
        raise RuntimeError(f"Chrome for Testing is missing: {executable}. Run npm run install-browser.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.Popen([str(executable), "--start-maximized", f"--user-data-dir={DATA_DIR}"], cwd=ROOT)
    except OSError as error:
        raise RuntimeError(f"Could not launch Chrome: {error}") from error

    print(f"Chrome: {executable}")
    print(f"Profile: {DATA_DIR}")


if __name__ == "__main__":
    try:
        launch()
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
