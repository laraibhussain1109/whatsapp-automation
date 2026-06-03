from whatsapp_automation.sender import WhatsAppWebSender


def test_sender_uses_current_whatsapp_attachment_selectors() -> None:
    assert "button[aria-label='Attach']" in WhatsAppWebSender.ATTACH_BUTTON_SELECTORS
    assert "span[data-icon='plus-rounded']" in WhatsAppWebSender.ATTACH_BUTTON_SELECTORS
    assert "input[type='file'][accept*='image']" in WhatsAppWebSender.FILE_INPUT_SELECTORS
    assert "button[aria-label='Send']" in WhatsAppWebSender.SEND_BUTTON_SELECTORS


def test_action_timeout_is_bounded() -> None:
    assert WhatsAppWebSender(timeout=30)._action_timeout() == 20
    assert WhatsAppWebSender(timeout=180)._action_timeout() == 60
    assert WhatsAppWebSender(timeout=600)._action_timeout() == 60
