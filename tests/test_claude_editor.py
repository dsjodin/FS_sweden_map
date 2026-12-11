"""Test av scripts/claude_editor.py utan nätverk: en påhittad klient spelar upp Claudes svar.

Kör: python tests/test_claude_editor.py
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import claude_editor as ce  # noqa: E402

DATA = {
    "half": 500,
    "buildings": [{"id": 7, "type": "Ekonomibyggnad", "purpose": "Ekonomibyggnad;Lada", "main": False, "area": 200,
                   "poly": [[0, 0], [20, 0], [20, 10], [0, 10], [0, 0]], "cx": 10, "cy": 5, "length": 20, "width": 10, "angle": 0},
                  {"id": 8, "type": "Bostad", "purpose": "", "main": True, "area": 96,
                   "poly": [[50, 50], [62, 50], [62, 58], [50, 58], [50, 50]], "cx": 56, "cy": 54, "length": 12, "width": 8, "angle": 0}],
    "fields": [{"nr": 1, "fruit": "vete", "ha": 1.0, "poly": [[-200, -200], [-100, -200], [-100, -100], [-200, -100]]}],
    "roads": [{"id": "r1", "klass": "länsväg", "points": [[-400, -50], [400, -50]]}],
    "waters": [{"id": "w1", "klass": "vattendrag", "linje": True, "points": [[-400, 200], [400, 220]]}],
    "catalog": [{"path": "a.i3d", "mod": "M", "name": "Röd lada", "category": "lada", "width": 10, "length": 20},
                {"path": "b.i3d", "mod": "M", "name": "Villa", "category": "hus", "width": 8, "length": 12}],
    "treeTypes": [{"art": "oak", "stage": "oak_stage04", "label": "Ek 4"}, {"art": "spruce", "stage": "spruce_stage03", "label": "Gran 3"}],
    "profiles": {"grusväg": ["grusväg", 3.5]}, "waterLines": {"bäck": [2.4, 0.7]}, "waterAreas": {"damm": 1.5},
}
USAGE = NS(input_tokens=1000, output_tokens=200, cache_read_input_tokens=500, cache_creation_input_tokens=0)


def tool(i, name, inp):
    return NS(type="tool_use", id=f"t{i}", name=name, input=inp)


class FakeClient:
    """Spelar upp svaren i tur och ordning och sparar anropen."""
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []
        self.beta = NS(messages=NS(create=self.create, count_tokens=lambda **k: NS(input_tokens=3000)))

    def create(self, **kw):
        self.calls.append({**kw, "messages": list(kw["messages"])})   # listan ändras efteråt
        return self.responses.pop(0)


def test_dataskydd():
    src = (ROOT / "scripts" / "claude_editor.py").read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    code = re.sub(r'""".*?"""', "", code, flags=re.S)                  # utan dokumentationen
    for bad in ("open(", "read_text", "read_bytes", "rasterio", "ortofoto", "fastighet", "Image."):
        assert bad not in code, f"claude_editor.py får inte innehålla {bad!r}"
    s = ce.Session(DATA, FakeClient([]))
    assert "ortofoto" not in s.system.lower() and "fastighet" not in s.system.lower()
    print("dataskydd: ok")


def test_kommandorad():
    fake = FakeClient([
        NS(stop_reason="tool_use", usage=USAGE, content=[NS(type="thinking", thinking="", signature="x"),
            tool(1, "punkt_vid", {"objekt": "fält 1", "riktning": "N", "avstand": 20})]),
        NS(stop_reason="tool_use", usage=USAGE, content=[tool(2, "rektangel", {"x": -150, "y": -30, "bredd": 100, "hojd": 100, "vridning": 0})]),
        NS(stop_reason="tool_use", usage=USAGE, content=[
            tool(3, "foresla_plantering", {"stage": "spruce_stage03", "punkter": [[-200, -80], [-100, -80], [-100, 20], [-200, 20]],
                                           "avstand": 5, "blandad": True, "fri_hojd": 0, "beskrivning": "granskog 1 ha norr om fält 1"}),
            tool(4, "foresla_vag", {"profil": "okänd", "punkter": [[0, 0], [10, 10]], "kurva": 0.5, "vagren": 0, "torra_diken": False,
                                    "diken": False, "vagbank": False, "beskrivning": "fel profil"})]),
        NS(stop_reason="end_turn", usage=USAGE, content=[NS(type="text", text="Jag föreslog en granskog på 1 ha.")]),
    ])
    s = ce.Session(DATA, fake)
    s.ask("granskog på 1 ha norr om fält 1", {"drawings": [], "placed": [], "start": {}})
    st = s.status()
    assert st["error"] is None, st["error"]
    assert [p["typ"] for p in st["proposals"]] == ["ritning"], st["proposals"]
    assert st["proposals"][0]["data"]["kind"] == "plantering"
    req = fake.calls[0]
    assert req["model"] == "claude-opus-5-5" and req["fallbacks"] == "default" and all(t["strict"] for t in req["tools"])
    # tankeblocket skickas tillbaka oförändrat, och felet i verktyg 4 blir is_error
    assert fake.calls[1]["messages"][1]["content"][0].type == "thinking"
    res3 = fake.calls[3]["messages"][-1]["content"]
    assert res3[1].get("is_error") and "profil" in res3[1]["content"]
    first = json.loads(fake.calls[1]["messages"][-1]["content"][0]["content"])
    assert first["punkt"] == [-150.0, -80.0], first                 # 20 m norr om fältets norra kant (y = -100)
    print(f"kommandorad: ok ({len(st['proposals'])} förslag, {st['usd']} USD)")


def test_byggnader():
    fake = FakeClient([NS(stop_reason="end_turn", usage=USAGE, content=[NS(type="text", text=json.dumps({"val": [
        {"byggnad": 7, "kandidat": 0, "vand": False, "motivering": "lada på ekonomibyggnaden"},
        {"byggnad": 8, "kandidat": 0, "vand": True, "motivering": "fel: lada på bostaden"},
        {"byggnad": 99, "kandidat": 1, "vand": False, "motivering": "finns inte"}]}))])])
    s = ce.Session(DATA, fake)
    est = s.estimate({"placed": []})
    assert est["konturer"] == 2 and est["usd"] > 0, est
    s.auto_buildings({"placed": []})
    st = s.status()
    assert st["error"] is None, st["error"]
    refs = [p["data"]["ref"] for p in st["proposals"]]
    assert refs == [7, 8], refs                                   # byggnad 99 finns inte och hoppas över
    assert "format" in fake.calls[0]["output_config"]
    print(f"byggnader: ok ({len(refs)} förslag, uppskattat {est['usd']} USD)")


if __name__ == "__main__":
    test_dataskydd()
    test_kommandorad()
    test_byggnader()
