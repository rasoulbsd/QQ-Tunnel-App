"""
Local full-stack test launcher for QQ Tunnel + Hysteria 2.

Starts all 4 components on localhost:
  1. Hysteria 2 Server  (:4443)
  2. QQ Server           (DNS :5354, spoofed sender test_mode)
  3. QQ Client           (h_inbound :10443, spoofed listener :19523)
  4. Hysteria 2 Client   (SOCKS5 :1080, HTTP :8080)

Architecture:
  [curl/browser] -> [SOCKS5 :1080] -> [Hysteria2 Client]
                                          |
                                     UDP to 127.0.0.1:10443
                                          |
                                   [QQ Client :10443]
                                     |            ^
                          DNS uplink |            | Spoofed downlink
                            to :5354 |            | on :19523
                                     v            |
                                   [QQ Server :5354 / :10444]
                                          |
                                     UDP to 127.0.0.1:4443
                                          |
                                   [Hysteria2 Server :4443] -> Internet
"""

import os
import signal
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable
HYSTERIA = os.path.join(ROOT, "hysteria", "hysteria.exe")


def check_prereqs():
    missing = []
    if not os.path.isfile(HYSTERIA):
        missing.append(f"Hysteria binary: {HYSTERIA}")
    if not os.path.isfile(os.path.join(ROOT, "hysteria", "cert.pem")):
        missing.append("TLS cert: hysteria/cert.pem")
    if not os.path.isfile(os.path.join(ROOT, "hysteria", "key.pem")):
        missing.append("TLS key: hysteria/key.pem")
    for cfg in ["config_local_server.json", "config_local_client.json", "local_spoof_ips.txt"]:
        if not os.path.isfile(os.path.join(ROOT, cfg)):
            missing.append(f"Config: {cfg}")
    if missing:
        print("Missing prerequisites:")
        for m in missing:
            print(f"  - {m}")
        sys.exit(1)


def bandwidth_test():
    """Download through SOCKS5 proxy and measure speed."""
    try:
        import socks  # PySocks
        socks_available = True
    except ImportError:
        socks_available = False

    if not socks_available:
        print("\n--- Bandwidth Test (HTTP proxy) ---")
        print("PySocks not installed, using HTTP proxy on :8080")
        proxy = urllib.request.ProxyHandler({
            "http": "http://127.0.0.1:8080",
            "https": "http://127.0.0.1:8080",
        })
        opener = urllib.request.build_opener(proxy)
    else:
        print("\n--- Bandwidth Test (SOCKS5 proxy) ---")
        socks.set_default_proxy(socks.SOCKS5, "127.0.0.1", 1080)
        import socket
        socket.socket = socks.socksocket
        opener = urllib.request.build_opener()

    test_sizes = [
        (100_000, "100 KB"),
        (1_000_000, "1 MB"),
    ]

    for size, label in test_sizes:
        url = f"http://speed.cloudflare.com/__down?bytes={size}"
        print(f"\n  Downloading {label} from Cloudflare...")
        try:
            start = time.monotonic()
            req = urllib.request.Request(url)
            resp = opener.open(req, timeout=30)
            data = resp.read()
            elapsed = time.monotonic() - start
            speed_kbps = (len(data) / 1024) / elapsed
            print(f"    Received: {len(data):,} bytes in {elapsed:.2f}s")
            print(f"    Speed:    {speed_kbps:.1f} KB/s ({speed_kbps * 8:.1f} Kbps)")
        except Exception as e:
            print(f"    FAILED: {e}")


def main():
    check_prereqs()

    processes = []

    def cleanup(signum=None, frame=None):
        print("\nShutting down all processes...")
        for name, p in processes:
            if p.poll() is None:
                p.terminate()
                print(f"  Stopped {name} (pid {p.pid})")
        for name, p in processes:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    print("=" * 60)
    print("  QQ Tunnel — Local Full-Stack Test")
    print("=" * 60)

    # 1. Hysteria server
    print("\n[1/4] Starting Hysteria 2 Server on :4443...")
    p = subprocess.Popen(
        [HYSTERIA, "server", "-c", os.path.join(ROOT, "hysteria", "server.yaml")],
        cwd=os.path.join(ROOT, "hysteria"),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    processes.append(("Hysteria Server", p))
    time.sleep(1.5)
    if p.poll() is not None:
        out = p.stdout.read().decode(errors="replace")
        print(f"  FAILED (exit {p.returncode}): {out}")
        cleanup()
    print("  OK")

    # 2. QQ Server
    print("[2/4] Starting QQ Server (DNS :5354, spoofed sender)...")
    p = subprocess.Popen(
        [PYTHON, os.path.join(ROOT, "main.py"), os.path.join(ROOT, "config_local_server.json")],
        cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    processes.append(("QQ Server", p))
    time.sleep(1.5)
    if p.poll() is not None:
        out = p.stdout.read().decode(errors="replace")
        print(f"  FAILED (exit {p.returncode}): {out}")
        cleanup()
    print("  OK")

    # 3. QQ Client
    print("[3/4] Starting QQ Client (h_inbound :10443, spoofed listen :19523)...")
    p = subprocess.Popen(
        [PYTHON, os.path.join(ROOT, "main.py"), os.path.join(ROOT, "config_local_client.json")],
        cwd=ROOT,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    processes.append(("QQ Client", p))
    time.sleep(1.5)
    if p.poll() is not None:
        out = p.stdout.read().decode(errors="replace")
        print(f"  FAILED (exit {p.returncode}): {out}")
        cleanup()
    print("  OK")

    # 4. Hysteria client
    print("[4/4] Starting Hysteria 2 Client (SOCKS5 :1080, HTTP :8080)...")
    p = subprocess.Popen(
        [HYSTERIA, "client", "-c", os.path.join(ROOT, "hysteria", "client.yaml")],
        cwd=os.path.join(ROOT, "hysteria"),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    processes.append(("Hysteria Client", p))
    time.sleep(2)
    if p.poll() is not None:
        out = p.stdout.read().decode(errors="replace")
        print(f"  FAILED (exit {p.returncode}): {out}")
        cleanup()
    print("  OK")

    # Check all still running
    all_ok = True
    for name, p in processes:
        if p.poll() is not None:
            print(f"\n  ERROR: {name} exited early (code {p.returncode})")
            all_ok = False
    if not all_ok:
        cleanup()

    print("\n" + "=" * 60)
    print("  All 4 processes running!")
    print("=" * 60)
    print("\n  SOCKS5 proxy:  127.0.0.1:1080")
    print("  HTTP proxy:    127.0.0.1:8080")
    print("\n  Manual test commands:")
    print("    curl --socks5 127.0.0.1:1080 http://httpbin.org/ip")
    print("    curl --proxy http://127.0.0.1:8080 http://httpbin.org/ip")
    print("    curl --socks5 127.0.0.1:1080 http://speed.cloudflare.com/__down?bytes=100000 -o NUL")

    # Auto bandwidth test
    run_bandwidth = True
    if "--no-test" in sys.argv:
        run_bandwidth = False

    if run_bandwidth:
        time.sleep(1)
        try:
            bandwidth_test()
        except Exception as e:
            print(f"\nBandwidth test error: {e}")

    print("\n\nPress Ctrl+C to stop all services...")
    try:
        while True:
            time.sleep(2)
            for name, p in processes:
                if p.poll() is not None:
                    print(f"\n  {name} exited (code {p.returncode})")
                    stdout_data = p.stdout.read().decode(errors="replace") if p.stdout else ""
                    if stdout_data:
                        print(f"  Output: {stdout_data[-500:]}")
                    cleanup()
    except KeyboardInterrupt:
        cleanup()


if __name__ == "__main__":
    main()
