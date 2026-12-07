import json
import platform
import shutil
import stat
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path


API_URL = "https://googlechromelabs.github.io/chrome-for-testing/last-known-good-versions-with-downloads.json"
ROOT = Path(__file__).resolve().parent.parent
INSTALL_DIR = ROOT / "chrome"


def browser_target():
    system = platform.system()
    machine = platform.machine().lower()
    if machine not in ("amd64", "x86_64"):
        raise RuntimeError(f"Unsupported architecture: {machine}")
    if system == "Windows":
        return "win64", "chrome-win64", "chrome.exe"
    if system == "Linux":
        return "linux64", "chrome-linux64", "chrome"
    raise RuntimeError(f"Unsupported platform: {system}; use Windows x64 or Linux x64.")


def download_url(platform_name):
    with urllib.request.urlopen(API_URL, timeout=30) as response:
        release = json.load(response)
    downloads = release["channels"]["Stable"]["downloads"]["chrome"]
    for download in downloads:
        if download["platform"] == platform_name:
            return download["url"]
    raise RuntimeError(f"Stable Chrome for Testing has no download for {platform_name}.")


def install():
    if sys.version_info < (3, 8):
        raise RuntimeError("Python 3.8 or newer is required.")
    platform_name, archive_folder, executable_name = browser_target()
    url = download_url(platform_name)

    with tempfile.TemporaryDirectory(prefix=".chrome-install-", dir=ROOT) as temporary:
        temporary_dir = Path(temporary)
        archive_path = temporary_dir / "chrome.zip"
        unpack_dir = temporary_dir / "unpacked"
        staging_dir = temporary_dir / "install"

        print(f"Downloading Chrome for Testing ({platform_name}) from {url}")
        with urllib.request.urlopen(url, timeout=60) as response, archive_path.open("wb") as archive_file:
            shutil.copyfileobj(response, archive_file)
        unpack_dir.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(unpack_dir)
            for item in archive.infolist():
                mode = item.external_attr >> 16 & 0o777
                extracted = unpack_dir / item.filename
                if mode and extracted.is_file():
                    extracted.chmod(mode)

        browser_dir = unpack_dir / archive_folder
        executable = browser_dir / executable_name
        if not executable.is_file():
            raise RuntimeError(f"Archive did not contain the expected executable: {executable_name}")
        shutil.move(str(browser_dir), str(staging_dir))

        if platform_name == "linux64":
            executable_in_staging = staging_dir / executable_name
            executable_in_staging.chmod(executable_in_staging.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        backup_dir = temporary_dir / "previous"
        if INSTALL_DIR.exists():
            INSTALL_DIR.rename(backup_dir)
        try:
            staging_dir.rename(INSTALL_DIR)
        except OSError:
            if backup_dir.exists() and not INSTALL_DIR.exists():
                backup_dir.rename(INSTALL_DIR)
            raise

    print(f"Chrome for Testing installed: {INSTALL_DIR / executable_name}")


if __name__ == "__main__":
    try:
        install()
    except (KeyError, OSError, RuntimeError, ValueError, zipfile.BadZipFile) as error:
        print(f"Chrome for Testing installation failed: {error}", file=sys.stderr)
        sys.exit(1)
