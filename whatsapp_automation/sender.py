"""Selenium automation for WhatsApp Web broadcasts."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from typing import Any

from .excel import Contact, render_message

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class BroadcastResult:
    """Result for one contact send attempt."""

    contact: Contact
    success: bool
    detail: str


class WhatsAppAutomationError(RuntimeError):
    """Base error for user-actionable WhatsApp automation failures."""


class WhatsAppLoginTimeoutError(WhatsAppAutomationError):
    """Raised when WhatsApp Web does not reach a logged-in state in time."""


class WhatsAppWebSender:
    """Send messages and image attachments through an existing WhatsApp Web session."""

    def __init__(
        self,
        *,
        browser: str = "chrome",
        profile_dir: str | Path = ".whatsapp_profile",
        driver_path: str | None = None,
        timeout: int = 180,
        headless: bool = False,
    ) -> None:
        self.browser = browser.lower()
        self.profile_dir = Path(profile_dir).expanduser().resolve()
        self.driver_path = driver_path
        self.timeout = timeout
        self.headless = headless
        self.driver: Any | None = None

    def __enter__(self) -> "WhatsAppWebSender":
        self.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def start(self) -> None:
        """Start the browser and wait until WhatsApp Web is authenticated."""

        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options as ChromeOptions
        from selenium.webdriver.chrome.service import Service as ChromeService
        from selenium.webdriver.edge.options import Options as EdgeOptions
        from selenium.webdriver.edge.service import Service as EdgeService

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        if self.browser == "edge":
            options = EdgeOptions()
            options.add_argument(f"--user-data-dir={self.profile_dir}")
            if self.headless:
                options.add_argument("--headless=new")
            service = EdgeService(executable_path=self.driver_path) if self.driver_path else EdgeService()
            self.driver = webdriver.Edge(service=service, options=options)
        elif self.browser == "chrome":
            options = ChromeOptions()
            options.add_argument(f"--user-data-dir={self.profile_dir}")
            options.add_argument("--disable-notifications")
            if self.headless:
                options.add_argument("--headless=new")
            service = ChromeService(executable_path=self.driver_path) if self.driver_path else ChromeService()
            self.driver = webdriver.Chrome(service=service, options=options)
        else:
            raise ValueError("browser must be 'chrome' or 'edge'")

        self.driver.maximize_window()
        self.driver.get("https://web.whatsapp.com/")
        self._wait_for_login()

    def close(self) -> None:
        if self.driver is not None:
            self.driver.quit()
            self.driver = None

    def _require_driver(self) -> Any:
        if self.driver is None:
            raise RuntimeError("Browser is not started")
        return self.driver

    def _wait_for_login(self) -> None:
        from selenium.common.exceptions import WebDriverException
        from selenium.webdriver.common.by import By

        driver = self._require_driver()
        deadline = time.monotonic() + self.timeout
        qr_prompt_shown = False
        while time.monotonic() < deadline:
            if self._is_logged_in(By):
                LOGGER.info("WhatsApp Web is loaded and logged in.")
                return

            if self._has_qr_code(By) and not qr_prompt_shown:
                LOGGER.info("A WhatsApp Web QR code is visible. Scan it with your phone to continue.")
                qr_prompt_shown = True

            try:
                driver.execute_script("return document.readyState")
            except WebDriverException:
                pass
            time.sleep(2)

        raise WhatsAppLoginTimeoutError(
            "Timed out waiting for WhatsApp Web to load or finish login. "
            f"Waited {self.timeout} seconds. If a QR code is visible, scan it with your phone; "
            "if the page is blank, check your internet connection, update Chrome/Edge, or try "
            "switching the config.json browser value between 'chrome' and 'edge'. You can also "
            "increase the config.json timeout value to 300."
        )

    def _is_logged_in(self, by: Any) -> bool:
        driver = self._require_driver()
        logged_in_selectors = (
            "div[aria-label='Chat list']",
            "div[data-testid='chat-list']",
            "div[role='grid']",
            "div[role='textbox'][contenteditable='true']",
            "footer div[role='textbox'][contenteditable='true']",
        )
        return any(driver.find_elements(by.CSS_SELECTOR, selector) for selector in logged_in_selectors)

    def _has_qr_code(self, by: Any) -> bool:
        driver = self._require_driver()
        qr_selectors = (
            "canvas",
            "div[data-testid='qrcode']",
            "div[data-ref]",
            "img[alt*='Scan']",
            "canvas[aria-label*='Scan']",
        )
        return any(driver.find_elements(by.CSS_SELECTOR, selector) for selector in qr_selectors)

    def send_to_contact(self, contact: Contact, *, image_path: str | Path, message_template: str | None) -> BroadcastResult:
        """Open one chat, attach the image, add the caption, and send it."""

        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        driver = self._require_driver()
        image = Path(image_path).expanduser().resolve()
        if not image.exists():
            raise FileNotFoundError(f"Image file not found: {image}")

        message = render_message(message_template, contact)
        url = f"https://web.whatsapp.com/send?phone={contact.phone}"
        driver.get(url)
        wait = WebDriverWait(driver, self.timeout)

        try:
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "footer div[role='textbox'][contenteditable='true']")))
        except TimeoutException:
            return BroadcastResult(contact, False, "chat did not open; verify the number has WhatsApp")

        try:
            attach_button = wait.until(
                EC.element_to_be_clickable(
                    (By.CSS_SELECTOR, "span[data-icon='plus'], span[data-icon='clip'], div[title='Attach']")
                )
            )
            attach_button.click()
            file_input = wait.until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "input[type='file'][accept*='image'], input[type='file']")
                )
            )
            file_input.send_keys(str(image))

            if message:
                caption_box = wait.until(
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, "div[role='textbox'][contenteditable='true'][aria-label*='caption' i], div[role='textbox'][contenteditable='true']")
                    )
                )
                caption_box.click()
                caption_box.send_keys(message)

            send_button = wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "span[data-icon='send'], span[data-icon='wds-ic-send-filled']"))
            )
            send_button.click()
            time.sleep(2)
            return BroadcastResult(contact, True, "sent")
        except TimeoutException as exc:
            return BroadcastResult(contact, False, f"send controls were not found: {exc.msg}")

    def broadcast(
        self,
        contacts: list[Contact],
        *,
        image_path: str | Path,
        message_template: str | None,
        delay_seconds: float = 5,
        dry_run: bool = False,
    ) -> list[BroadcastResult]:
        """Send the configured image and message to every contact."""

        results: list[BroadcastResult] = []
        for index, contact in enumerate(contacts, start=1):
            if dry_run:
                preview = quote(render_message(message_template, contact))
                detail = f"DRY RUN ONLY - not sent; preview URL: https://web.whatsapp.com/send?phone={contact.phone}&text={preview}"
                results.append(BroadcastResult(contact, True, detail))
                continue

            LOGGER.info("Sending %s/%s to %s", index, len(contacts), contact.phone)
            result = self.send_to_contact(contact, image_path=image_path, message_template=message_template)
            results.append(result)
            if index < len(contacts):
                time.sleep(delay_seconds)
        return results
