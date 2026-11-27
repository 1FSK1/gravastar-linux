"""Hardware-free regression tests for the recovered GravaStar M1 light protocol."""
from importlib.machinery import SourceFileLoader
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "gravastar-battery"
backend = SourceFileLoader("gravastar_battery", str(BACKEND)).load_module()


def test_flash_selectors():
    expected = {
        0x00: 0x00, 0x02: 0x04, 0x07: 0xAB, 0x08: 0xAD,
        0x09: 0xAF, 0x0A: 0xB1, 0x0B: 0xB3,
    }
    for map_offset, selector in expected.items():
        assert backend.flash_selector_for_field(map_offset) == selector
    assert backend.make_write_setting_report(0x08, 30)[4] == 0xAD
    assert backend.make_write_setting_report(0x0B, 1)[4] == 0xB3


def test_light_block_report_layout_and_checksums():
    values = {
        "light_mode": 2, "light_red": 10, "light_green": 20,
        "light_blue": 30, "light_speed": 4, "light_brightness": 5,
    }
    report = backend.make_light_block_report(values)
    assert len(report) == backend.REPORT_SIZE == 17
    assert report[:6] == bytes([0x08, 0x07, 0, 0, 0xA0, 0x07])
    assert report[6:12] == bytes([2, 10, 20, 30, 4, 5])
    assert report[12] == ((0x55 - sum(report[6:12])) & 0xFF)
    assert report[16] == ((0x55 - sum(report[:16])) & 0xFF)


def test_read_request_uses_flash_address_and_length():
    original = backend.query_report
    captured = {}
    response = bytearray([0x08, 0x08, 0, 0, 0, 9] + [0] * 10 + [0])
    response[6:15] = bytes(range(9))
    response[16] = (0x4D - sum(response[1:16])) & 0xFF

    def fake_query(fd, command, report_id, **kwargs):
        captured["command"] = bytes(command)
        captured["report_id"] = report_id
        return bytes(response)

    backend.query_report = fake_query
    try:
        result = backend.read_flash_data(123, 0xA0, 9)
        assert result == bytes(range(9))
        command = captured["command"]
        assert command[:6] == bytes([0x08, 0x08, 0x00, 0x00, 0xA0, 9])
        assert command[16] == ((0x55 - sum(command[:16])) & 0xFF)
    finally:
        backend.query_report = original


def test_light_block_readback_checksums():
    raw = bytearray([2, 10, 20, 30, 4, 5, 0, 1, 0])
    raw[6] = (0x55 - sum(raw[:6])) & 0xFF
    raw[8] = (0x55 - raw[7]) & 0xFF
    original = backend.read_flash_data
    backend.read_flash_data = lambda fd, address, length=1, **kwargs: (
        bytes(raw) if (address, length) == (0xA0, 9) else None
    )
    try:
        settings, error = backend.read_light_block(123)
        assert error is None
        assert settings["light_mode"] == 2
        assert settings["light_red"] == 10
        assert settings["light_brightness"] == 5
        assert settings["light_enabled"] == 1

        raw[6] ^= 0x01
        settings, error = backend.read_light_block(123)
        assert settings is None and "block checksum mismatch" in error
    finally:
        backend.read_flash_data = original


if __name__ == "__main__":
    test_flash_selectors()
    test_light_block_report_layout_and_checksums()
    test_read_request_uses_flash_address_and_length()
    test_light_block_readback_checksums()
    print("PASS: selectors, read request, HID report layout and LED block checksums")
