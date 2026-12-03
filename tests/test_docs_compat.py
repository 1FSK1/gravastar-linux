"""The README tells which mice and receivers are supported and what was tested. These tests keep that
table in step with the code, so that a new model or receiver ID cannot be added without the README (and the
compatibility form) saying so."""
import re
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FORM = (ROOT / ".github/ISSUE_TEMPLATE/compatibility-report.yml").read_text(encoding="utf-8")
RULES = (ROOT / "99-gravastar-mouse.rules").read_text(encoding="utf-8")
backend = SourceFileLoader("gravastar_battery_docs", str(ROOT / "gravastar-battery")).load_module()

ENGLISH, POLISH = README.split("\n## Po polsku\n")
TESTED = {"English": "**Tested**", "Polish": "**Przetestowana**"}
# MID -> (name in the software, name in the shop as written in the README)
SHOP = {0x01: "GravaStar Mercury M1 Pro", 0x02: "GravaStar Mercury M2", 0x03: "GravaStar Mercury X PRO (8K)",
        0x04: "GravaStar Mercury X", 0x05: "GravaStar X AIR"}


def rows(section):
    return [line for line in section.splitlines() if line.startswith("| GravaStar")]


def test_every_supported_model_has_a_row_in_both_languages():
    assert set(SHOP) == backend.SUPPORTED_MIDS
    for language, section in (("English", ENGLISH), ("Polish", POLISH)):
        found = rows(section)
        assert len(found) == len(backend.SUPPORTED_MIDS), language
        for mid, shop in SHOP.items():
            software = backend.MODEL_NAMES[mid].replace("GravaStar ", "")
            row = next((line for line in found if line.startswith(f"| {shop} |")), None)
            assert row is not None, (language, shop)
            cells = [cell.strip() for cell in row.strip("|").split("|")]
            assert cells[1] == software, (language, row)
            assert cells[2] == f"{mid:02x}", (language, row)
            assert cells[3] == backend.MOUSE_SENSORS[mid], (language, row)


def test_only_the_m1_pro_is_marked_as_tested():
    for language, section in (("English", ENGLISH), ("Polish", POLISH)):
        found = rows(section)
        tested = [line for line in found if "**Tested**" in line or "**Przetestowana**" in line]
        assert len(tested) == 1 and tested[0].startswith("| GravaStar Mercury M1 Pro |"), language


def test_every_receiver_id_is_listed_and_only_f548_is_tested():
    for language, section in (("English", ENGLISH), ("Polish", POLISH)):
        for pid in backend.SUPPORTED_PIDS:
            assert f"`{backend.VID}:{pid}`" in section, (language, pid)
        tested = [line for line in section.splitlines()
                  if line.startswith("|") and ("**Tested**" in line or "**Przetestowane**" in line) and "`3554:" in line]
        assert len(tested) == 1 and "`3554:f548`" in tested[0], language


def test_the_udev_rule_and_the_daemon_know_the_same_receivers():
    assert set(re.findall(r'idProduct\}=="([0-9a-f]{4})"', RULES)) == backend.SUPPORTED_PIDS


def test_names_people_search_for_are_in_the_readme():
    head = README[:README.index("## English")]
    for name in ("Mercury M1 Pro", "Mercury M2", "Mercury X PRO", "Mercury X ", "X AIR", "KDE Plasma 6", "Linux"):
        assert name in head, name


def test_the_compatibility_form_lists_every_model_and_asks_for_the_receiver():
    for mid, shop in SHOP.items():
        software = backend.MODEL_NAMES[mid].replace("GravaStar ", "")
        assert re.search(rf"- {re.escape(shop.replace(' (8K)', ''))} \({re.escape(software)}, MID {mid:02x}\)", FORM), shop
    assert "lsusb | grep 3554" in FORM and "id: receiver" in FORM and "id: connection" in FORM
    assert "lsusb | grep 3554" in README


def test_the_readme_says_what_is_not_tested():
    for needle in ("Not tested", "Untested", "unconfirmed", "Bluetooth", "Nieprzetestowan", "Nieprzetestowane", "niepotwierdzon"):
        assert needle in README, needle
