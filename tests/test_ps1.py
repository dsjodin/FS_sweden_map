"""PowerShell-skripten i tools/ ska vara UTF-8 med BOM.

Windows PowerShell 5.1 läser en fil utan BOM som Windows-1252. Då blir till exempel "Ä" till "Ã„",
och "„" räknas som ett citattecken, så skriptet går inte att köra.

Kör: python tests/test_ps1.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
bad = [p.name for p in sorted((ROOT / "tools").glob("*.ps1")) if not p.read_bytes().startswith(b"\xef\xbb\xbf")]
if bad:
    sys.exit("Saknar UTF-8 BOM: " + ", ".join(bad))
print("ps1: ok")
