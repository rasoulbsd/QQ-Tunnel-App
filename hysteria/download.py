"""Download Hysteria 2 binary for the current platform."""

import os
import platform
import sys
import urllib.request
import zipfile
import io

HYSTERIA_VERSION = "v2.6.1"
BASE_URL = f"https://github.com/apernet/hysteria/releases/download/app%2F{HYSTERIA_VERSION}"

def get_binary_name():
    system = platform.system().lower()
    machine = platform.machine().lower()

    arch_map = {
        "x86_64": "amd64",
        "amd64": "amd64",
        "aarch64": "arm64",
        "arm64": "arm64",
        "armv7l": "armv7",
    }
    arch = arch_map.get(machine)
    if not arch:
        sys.exit(f"Unsupported architecture: {machine}")

    if system == "windows":
        return f"hysteria-windows-{arch}.exe"
    elif system == "linux":
        return f"hysteria-linux-{arch}"
    elif system == "darwin":
        return f"hysteria-darwin-{arch}"
    else:
        sys.exit(f"Unsupported OS: {system}")


def main():
    binary_name = get_binary_name()
    url = f"{BASE_URL}/{binary_name}"
    out_dir = os.path.dirname(os.path.abspath(__file__))

    if platform.system().lower() == "windows":
        out_name = "hysteria.exe"
    else:
        out_name = "hysteria"

    out_path = os.path.join(out_dir, out_name)

    if os.path.exists(out_path):
        print(f"Already exists: {out_path}")
        return

    print(f"Downloading {binary_name} ({HYSTERIA_VERSION})...")
    print(f"URL: {url}")

    urllib.request.urlretrieve(url, out_path)

    if platform.system().lower() != "windows":
        os.chmod(out_path, 0o755)

    print(f"Saved to: {out_path}")
    print("Done!")


if __name__ == "__main__":
    main()
