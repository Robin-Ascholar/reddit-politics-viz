"""Restore the four frozen A3 tables from Git history or GitHub."""
import hashlib
from pathlib import Path
import subprocess
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
REV = "247ab7409b2b280113dc1a45ac4d12f642306b8b"
BASE = f"https://raw.githubusercontent.com/Robin-Ascholar/reddit-politics-viz/{REV}"
FILES = {
    "reports/A3/E3_稳定性/E3_自助法_全部合格词.csv": "9a43cd6c82745afdeb708b7d83df59042f8fe35ab522123cfb14d5375fb8502e",
    "reports/A3/E5_正式分析与交付/E5_分主题_全部合格词_bootstrap.csv": "9ec61c0698c0c498d89433d4f790679ed5ae060ca6865d3db8dd0a0ef86f8fb6",
    "reports/A3/E5_正式分析与交付/E5_总体_全部合格词.csv": "16c861baa4d10409270388a775c19ed3483b3f8cba5a2341ca7496547f918ea4",
    "reports/A3/E5_正式分析与交付/E5_源平衡_全部合格词.csv": "0a8eb77ed191d9dfc43e2a869d37971f01b9270edcad76f8c126916b2c03aba8",
}


def restore(name, digest):
    path = ROOT / name
    if path.exists():
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"Local file differs, refusing to overwrite: {name}")
        return
    try:
        data = subprocess.check_output(
            ["git", "show", f"{REV}:{name}"], cwd=ROOT, stderr=subprocess.DEVNULL
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        with urlopen(f"{BASE}/{quote(name)}", timeout=90) as response:
            data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f"SHA-256 mismatch: {name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(data)


if __name__ == "__main__":
    for filename, checksum in FILES.items():
        restore(filename, checksum)
        print("Verified", filename)
