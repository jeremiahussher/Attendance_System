"""Network and browser setup for interactive classroom launches."""
import http.client
import ipaddress
import os
import socket
import subprocess
import time
import webbrowser
from pathlib import Path


def adapters():
    if os.name != "nt":
        return []
    # Use physical adapter type rather than localized names or the hostname,
    # which can resolve to a VPN, a virtual switch or a disconnected adapter.
    script = """
    $ErrorActionPreference = 'Stop'
    $types = @{}
    foreach ($a in Get-NetAdapter -Physical) {
        if ($a.Status -ne 'Up') { continue }
        if ($a.ifType -eq 71 -or $a.PhysicalMediaType -match '802.11|Wireless') {
            $types[[int]$a.ifIndex] = 'wifi'
        } elseif ($a.ifType -eq 6 -or $a.PhysicalMediaType -match '802.3') {
            $types[[int]$a.ifIndex] = 'ethernet'
        }
    }
    foreach ($ip in Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred) {
        $kind = $types[[int]$ip.InterfaceIndex]
        if ($kind -and -not $ip.SkipAsSource) {
            Write-Output "$kind $($ip.IPAddress)"
        }
    }
    """
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        output = subprocess.check_output(
            [str(shell), "-NoProfile", "-NonInteractive", "-Command", script],
            timeout=15, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.split() for line in output.decode("ascii", "ignore").splitlines()
            if len(line.split()) == 2]


def private_address(candidates):
    networks = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    for preferred in ("wifi", "ethernet"):
        for kind, address in candidates:
            if kind != preferred:
                continue
            try:
                ip = ipaddress.IPv4Address(address)
            except ValueError:
                continue
            if any(ip in net for net in networks):
                return str(ip)
    return None


def listener(port, lan):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("0.0.0.0" if lan else "127.0.0.1", port))
        sock.listen()
        return sock
    except OSError as exc:
        sock.close()
        if isinstance(exc, PermissionError) or exc.errno in (48, 98, 10048):
            raise SystemExit(f"AttendTrack cannot start. Port {port} is already in use or reserved. "
                             "Stop your previous AttendTrack session with Ctrl+C or Shift+F5, then retry.") from None
        raise


def open_when_ready(port):
    for _ in range(60):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        try:
            client.request("GET", "/")
            response = client.getresponse()
            if response.status == 200 and b"AttendTrack" in response.read():
                break
        except (OSError, http.client.HTTPException):
            pass
        finally:
            client.close()
        time.sleep(.2)
    else:
        print("The home page did not respond. Check the terminal and open the Local URL manually.")
        return
    try:
        if webbrowser.open(f"http://127.0.0.1:{port}"):
            return
    except (webbrowser.Error, OSError):
        pass
    print("Open the Local URL manually in your browser.")
