"""Byggeditorns skydd mot frågor från andra webbsidor (byggeditor.cross_site).
Kör: python tests/test_byggeditor.py"""
import sys
from email.message import Message
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import byggeditor  # noqa: E402


def headers(**kw):
    """Som self.headers i BaseHTTPRequestHandler: skiftlägesokänsliga namn."""
    m = Message()
    for k, v in kw.items():
        m[k.replace("_", "-")] = v
    return m


def test_samma_sida_slapps_igenom():
    assert not byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="http://ClaudeVM:8080"))
    assert not byggeditor.cross_site(headers(Host="claudevm:8080", Origin="http://ClaudeVM:8080"))
    assert not byggeditor.cross_site(headers(Host="192.168.1.20:8080", Origin="http://192.168.1.20:8080",
                                             Sec_Fetch_Site="same-origin"))


def test_utan_origin_slapps_igenom():
    """curl, PowerShell (spel_export.ps1) och äldre webbläsare skickar ingen Origin."""
    assert not byggeditor.cross_site(headers(Host="ClaudeVM:8080"))
    assert not byggeditor.cross_site(headers())


def test_annan_sida_stoppas():
    assert byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="http://evil.example"))
    assert byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="http://ClaudeVM:9090"))   # annan port
    assert byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="null"))
    assert byggeditor.cross_site(headers(Host="ClaudeVM:8080", Sec_Fetch_Site="cross-site"))
    assert byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="http://ClaudeVM:8080", Sec_Fetch_Site="cross-site"))


def test_same_site_med_samma_vard_slapps_igenom():
    """same-site (t.ex. annan port på samma dator) avgörs av Origin, inte av Sec-Fetch-Site."""
    assert not byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="http://ClaudeVM:8080", Sec_Fetch_Site="same-site"))
    assert byggeditor.cross_site(headers(Host="ClaudeVM:8080", Origin="http://ClaudeVM:5173", Sec_Fetch_Site="same-site"))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("byggeditor: ok")


def test_kartans_adress():
    assert byggeditor.split_map_path("/k/tysslinge/api/data") == ("tysslinge", "/api/data")
    assert byggeditor.split_map_path("/k/vreta_2/") == ("vreta_2", "/")
    assert byggeditor.split_map_path("/k/vreta_2") == ("vreta_2", "")
    assert byggeditor.split_map_path("/k/a/assets/x.js") == ("a", "/assets/x.js")
    assert byggeditor.split_map_path("/api/kartor") == (None, "/api/kartor")
    assert byggeditor.split_map_path("/") == (None, "/")
    for bad in ("/k/../api/data", "/k/Tysslinge/api/data", "/k//api", "/k/a.b/"):
        assert byggeditor.split_map_path(bad)[0] is None
