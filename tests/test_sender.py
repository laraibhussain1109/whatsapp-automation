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
