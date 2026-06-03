from whatsapp_automation.sender import WhatsAppWebSender


def test_sender_uses_current_whatsapp_attachment_selectors() -> None:
    assert "button[aria-label='Attach']" in WhatsAppWebSender.ATTACH_BUTTON_SELECTORS
    assert "span[data-icon='plus-rounded']" in WhatsAppWebSender.ATTACH_BUTTON_SELECTORS
    assert "input[type='file'][accept*='image']" in WhatsAppWebSender.FILE_INPUT_SELECTORS
    assert "button[aria-label='Send']" in WhatsAppWebSender.SEND_BUTTON_SELECTORS
    assert "//span[@data-icon='send']/ancestor::*[@role='button' or self::button][1]" in WhatsAppWebSender.SEND_BUTTON_XPATHS


def test_action_timeout_is_bounded() -> None:
    assert WhatsAppWebSender(timeout=30)._action_timeout() == 20
    assert WhatsAppWebSender(timeout=180)._action_timeout() == 60
    assert WhatsAppWebSender(timeout=600)._action_timeout() == 60


def test_bottom_right_send_fallback_script_targets_preview_button() -> None:
    class FakeDriver:
        def execute_script(self, script: str, *args: object) -> None:
            assert "viewportWidth * 0.85" in script
            assert "viewportHeight * 0.70" in script
            assert "document.elementFromPoint(x, y)" in script
            assert "looksLikePreviewSend" in script
            assert "isDark(element)" in script
            return None

    sender = WhatsAppWebSender()
    sender.driver = FakeDriver()

    assert sender._find_send_button_at_preview_position() is None


def test_file_inputs_do_not_need_to_be_visible() -> None:
    class FakeElement:
        def is_displayed(self) -> bool:
            return False

    class FakeDriver:
        def find_elements(self, by: str, selector: str) -> list[FakeElement]:
            return [FakeElement()] if selector == "input[type='file']" else []

    class FakeBy:
        CSS_SELECTOR = "css selector"

    sender = WhatsAppWebSender()
    sender.driver = FakeDriver()

    assert sender._find_first(FakeBy, ("input[type='file']",), require_displayed=False) is not None
    assert sender._find_first(FakeBy, ("input[type='file']",), require_displayed=True) is None


def test_photo_video_input_prefers_image_over_sticker_or_document_inputs() -> None:
    class FakeDriver:
        def execute_script(self, script: str, *args: object) -> str:
            assert "querySelectorAll('input[type=\"file\"]')" in script
            assert "webp" in script
            assert "application" in script
            assert "score" in script
            return "photo-video-input"

    sender = WhatsAppWebSender()
    sender.driver = FakeDriver()

    assert sender._find_photo_video_input() == "photo-video-input"


def test_only_jpg_jpeg_png_are_allowed_for_image_broadcasts() -> None:
    assert WhatsAppWebSender.IMAGE_EXTENSIONS == (".jpg", ".jpeg", ".png")


def test_press_enter_targets_caption_box_before_global_fallback(monkeypatch) -> None:
    import sys
    import types

    selenium = types.ModuleType("selenium")
    webdriver = types.ModuleType("selenium.webdriver")
    common = types.ModuleType("selenium.webdriver.common")
    action_chains = types.ModuleType("selenium.webdriver.common.action_chains")
    keys = types.ModuleType("selenium.webdriver.common.keys")

    class ActionChains:
        def __init__(self, driver: object) -> None:
            raise AssertionError("global ActionChains fallback should not be used when caption target accepts Enter")

    class Keys:
        ENTER = "<ENTER>"

    action_chains.ActionChains = ActionChains
    keys.Keys = Keys
    monkeypatch.setitem(sys.modules, "selenium", selenium)
    monkeypatch.setitem(sys.modules, "selenium.webdriver", webdriver)
    monkeypatch.setitem(sys.modules, "selenium.webdriver.common", common)
    monkeypatch.setitem(sys.modules, "selenium.webdriver.common.action_chains", action_chains)
    monkeypatch.setitem(sys.modules, "selenium.webdriver.common.keys", keys)

    class FakeTarget:
        def __init__(self) -> None:
            self.clicked = False
            self.sent_keys: list[str] = []

        def click(self) -> None:
            self.clicked = True

        def send_keys(self, value: str) -> None:
            self.sent_keys.append(value)

    target = FakeTarget()
    WhatsAppWebSender()._press_enter_to_send(target)

    assert target.clicked is True
    assert target.sent_keys == ["<ENTER>"]


def test_copy_image_to_clipboard_uses_windows_image_clipboard(monkeypatch, tmp_path) -> None:
    image = tmp_path / "poster.jpg"
    image.write_bytes(b"not a real image for this unit test")
    captured: dict[str, object] = {}

    monkeypatch.setattr("whatsapp_automation.sender.shutil.which", lambda name: "powershell" if name == "powershell" else None)

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return object()

    monkeypatch.setattr("whatsapp_automation.sender.subprocess.run", fake_run)

    assert WhatsAppWebSender()._copy_image_to_clipboard(image) is True
    command = captured["command"]
    assert command[:3] == ["powershell", "-NoProfile", "-STA"]
    script = command[-1]
    assert "System.Windows.Forms.Clipboard" in script
    assert "SetImage" in script
    assert str(image) in script
    assert captured["kwargs"]["timeout"] == 20
