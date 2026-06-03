"""Selenium automation for WhatsApp Web broadcasts."""

from __future__ import annotations

import logging
import shutil
import subprocess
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

    ATTACH_BUTTON_SELECTORS = (
        "button[aria-label='Attach']",
        "div[aria-label='Attach']",
        "span[data-icon='plus-rounded']",
        "span[data-icon='plus']",
        "span[data-icon='clip']",
        "div[title='Attach']",
    )
    FILE_INPUT_SELECTORS = (
        "input[type='file'][accept*='image']",
        "input[type='file'][accept*='video']",
        "input[type='file']",
    )
    IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")
    CAPTION_BOX_SELECTORS = (
        "div[aria-placeholder='Add a caption'][contenteditable='true']",
        "div[aria-label='Add a caption'][contenteditable='true']",
        "div[role='textbox'][contenteditable='true']",
    )
    CHAT_BOX_SELECTORS = (
        "footer div[role='textbox'][contenteditable='true']",
        "div[aria-placeholder='Type a message'][contenteditable='true']",
        "div[aria-label='Type a message'][contenteditable='true']",
        "div[data-testid='conversation-compose-box-input']",
    )
    SEND_BUTTON_SELECTORS = (
        "button[aria-label='Send']",
        "div[aria-label='Send']",
        "div[aria-label='Send'][role='button']",
        "span[data-icon='send']",
        "span[data-icon='wds-ic-send-filled']",
    )
    SEND_BUTTON_XPATHS = (
        "//button[@aria-label='Send']",
        "//div[@aria-label='Send' and @role='button']",
        "//span[@data-icon='send']/ancestor::*[@role='button' or self::button][1]",
        "//span[@data-icon='wds-ic-send-filled']/ancestor::*[@role='button' or self::button][1]",
    )
    MEDIA_PREVIEW_CLOSE_SELECTORS = (
        "span[data-icon='x-viewer']",
        "button[aria-label='Close']",
        "div[aria-label='Close']",
    )
    INVALID_NUMBER_SELECTORS = (
        "div[role='dialog']",
        "div[data-testid='popup-controls-ok']",
    )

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

    def _action_timeout(self) -> int:
        return max(20, min(60, self.timeout // 3))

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

    def _find_first(self, by: Any, selectors: tuple[str, ...], *, require_displayed: bool = True) -> Any | None:
        driver = self._require_driver()
        for selector in selectors:
            elements = driver.find_elements(by.CSS_SELECTOR, selector)
            if require_displayed:
                elements = [element for element in elements if element.is_displayed()]
            if elements:
                return elements[-1]
        return None

    def _find_first_xpath(self, by: Any, xpaths: tuple[str, ...], *, require_displayed: bool = True) -> Any | None:
        driver = self._require_driver()
        for xpath in xpaths:
            elements = driver.find_elements(by.XPATH, xpath)
            if require_displayed:
                elements = [element for element in elements if element.is_displayed()]
            if elements:
                return elements[-1]
        return None

    def _click(self, element: Any) -> None:
        driver = self._require_driver()
        clickable = driver.execute_script(
            """
            const element = arguments[0];
            return element.closest('button,[role="button"],div[aria-label="Send"]') || element;
            """,
            element,
        )
        try:
            clickable.click()
        except Exception:
            driver.execute_script("arguments[0].click();", clickable)

    def _wait_for_selector(
        self,
        by: Any,
        selectors: tuple[str, ...],
        *,
        description: str,
        require_displayed: bool = True,
    ) -> Any:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.support.ui import WebDriverWait

        def locate(_: Any) -> Any | bool:
            return self._find_first(by, selectors, require_displayed=require_displayed) or False

        try:
            return WebDriverWait(self._require_driver(), self._action_timeout()).until(locate)
        except TimeoutException as exc:
            joined = "; ".join(selectors)
            visibility = "visible " if require_displayed else ""
            raise TimeoutException(f"{description} {visibility}was not found. Tried selectors: {joined}") from exc

    def _find_photo_video_input(self) -> Any | None:
        driver = self._require_driver()
        return driver.execute_script(
            """
            const inputs = [...document.querySelectorAll('input[type="file"]')];
            const scored = inputs.map((input, index) => {
              const accept = (input.getAttribute('accept') || '').toLowerCase();
              let score = 0;
              if (accept.includes('image/') || accept.includes('image/*')) score += 20;
              if (accept.includes('video/') || accept.includes('video/*')) score += 8;
              if (accept.includes('jpeg') || accept.includes('jpg') || accept.includes('png')) score += 6;
              if (accept.includes('webp') && !accept.includes('jpeg') && !accept.includes('jpg') && !accept.includes('png')) score -= 50;
              if (accept.includes('application') || accept.includes('pdf')) score -= 10;
              if (!accept) score -= 20;
              return { input, score, index, accept };
            }).filter(({ score }) => score > 0);
            scored.sort((a, b) => (b.score - a.score) || (b.index - a.index));
            return scored.length ? scored[0].input : null;
            """
        )

    def _wait_for_photo_video_input(self, by: Any) -> Any:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.support.ui import WebDriverWait

        def locate(_: Any) -> Any | bool:
            return self._find_photo_video_input() or False

        try:
            return WebDriverWait(self._require_driver(), self._action_timeout()).until(locate)
        except TimeoutException:
            return self._wait_for_selector(
                by,
                self.FILE_INPUT_SELECTORS,
                description="image/video upload input",
                require_displayed=False,
            )

    def _copy_image_to_clipboard(self, image: Path) -> bool:
        """Copy an image to the Windows clipboard so WhatsApp receives it as pasted media."""

        powershell = shutil.which("powershell") or shutil.which("powershell.exe") or shutil.which("pwsh")
        if powershell is None:
            return False

        escaped_path = str(image).replace("'", "''")
        script = (
            "$ErrorActionPreference = 'Stop'; "
            "Add-Type -AssemblyName System.Windows.Forms; "
            "Add-Type -AssemblyName System.Drawing; "
            f"$imagePath = '{escaped_path}'; "
            "$image = [System.Drawing.Image]::FromFile($imagePath); "
            "try { [System.Windows.Forms.Clipboard]::SetImage($image) } finally { $image.Dispose() }"
        )
        command = [powershell, "-NoProfile"]
        if Path(powershell).name.lower().startswith("powershell"):
            command.append("-STA")
        command.extend(["-Command", script])
        try:
            subprocess.run(command, check=True, capture_output=True, text=True, timeout=20)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            LOGGER.warning("Could not copy image to clipboard; falling back to attachment input: %s", exc)
            return False
        return True

    def _paste_image_from_clipboard(self, by: Any, image: Path) -> bool:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import WebDriverWait

        if not self._copy_image_to_clipboard(image):
            return False

        chat_box = self._wait_for_selector(by, self.CHAT_BOX_SELECTORS, description="message text box")
        chat_box.click()
        ActionChains(self._require_driver()).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()

        try:
            WebDriverWait(self._require_driver(), self._action_timeout()).until(
                lambda _: self._is_media_preview_open() or self._find_first(by, self.CAPTION_BOX_SELECTORS)
            )
        except TimeoutException:
            LOGGER.warning("Pasting image from clipboard did not open WhatsApp media preview; falling back to attachment input.")
            return False
        return True

    def _attach_image_from_file_input(self, by: Any, image: Path) -> None:
        attach_button = self._find_first(by, self.ATTACH_BUTTON_SELECTORS)
        if attach_button is not None:
            self._click(attach_button)
            time.sleep(1)

        file_input = self._wait_for_photo_video_input(by)
        file_input.send_keys(str(image))
        time.sleep(2)

    def _find_bottom_right_send_button(self) -> Any | None:
        driver = self._require_driver()
        return driver.execute_script(
            """
            const candidates = [...document.querySelectorAll('button,[role="button"],div[aria-label="Send"]')];
            const viewportWidth = window.innerWidth || document.documentElement.clientWidth;
            const viewportHeight = window.innerHeight || document.documentElement.clientHeight;
            const visible = candidates
              .map((element) => ({ element, rect: element.getBoundingClientRect() }))
              .filter(({ rect }) => rect.width > 20 && rect.height > 20)
              .filter(({ rect }) => rect.left > viewportWidth * 0.70 && rect.top > viewportHeight * 0.60)
              .sort((a, b) => (b.rect.bottom - a.rect.bottom) || (b.rect.right - a.rect.right));
            return visible.length ? visible[0].element : null;
            """
        )

    def _find_send_button_at_preview_position(self) -> Any | None:
        driver = self._require_driver()
        return driver.execute_script(
            """
            const viewportWidth = window.innerWidth || document.documentElement.clientWidth;
            const viewportHeight = window.innerHeight || document.documentElement.clientHeight;
            const points = [
              [viewportWidth - 58, viewportHeight - 64],
              [viewportWidth - 72, viewportHeight - 72],
              [viewportWidth * 0.97, viewportHeight * 0.92],
            ];
            const isDark = (element) => {
              const color = getComputedStyle(element).backgroundColor || '';
              const match = color.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
              return Boolean(match) && Number(match[1]) < 90 && Number(match[2]) < 90 && Number(match[3]) < 90;
            };
            const looksLikePreviewSend = (element) => {
              const label = `${element.getAttribute('aria-label') || ''} ${element.getAttribute('title') || ''}`;
              if (/send/i.test(label) || element.querySelector('[data-icon="send"],[data-icon="wds-ic-send-filled"]')) {
                return true;
              }
              const rect = element.getBoundingClientRect();
              return rect.width >= 40 && rect.width <= 110
                && rect.height >= 40 && rect.height <= 110
                && rect.left > viewportWidth * 0.85
                && rect.top > viewportHeight * 0.70
                && isDark(element);
            };
            for (const [x, y] of points) {
              const element = document.elementFromPoint(x, y);
              if (!element) continue;
              let candidate = element.closest('button,[role="button"],div[aria-label="Send"]') || element;
              for (let depth = 0; candidate && depth < 5; depth += 1, candidate = candidate.parentElement) {
                if (looksLikePreviewSend(candidate)) {
                  return candidate;
                }
              }
            }
            return null;
            """
        )

    def _is_media_preview_open(self) -> bool:
        from selenium.webdriver.common.by import By

        return bool(
            self._find_send_button_at_preview_position()
            or self._find_first(By, self.MEDIA_PREVIEW_CLOSE_SELECTORS)
        )

    def _wait_for_send_button(self, by: Any) -> Any:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.support.ui import WebDriverWait

        def locate(_: Any) -> Any | bool:
            return (
                self._find_first(by, self.SEND_BUTTON_SELECTORS)
                or self._find_first_xpath(by, self.SEND_BUTTON_XPATHS)
                or self._find_bottom_right_send_button()
                or self._find_send_button_at_preview_position()
                or False
            )

        try:
            return WebDriverWait(self._require_driver(), self._action_timeout()).until(locate)
        except TimeoutException as exc:
            css = "; ".join(self.SEND_BUTTON_SELECTORS)
            xpaths = "; ".join(self.SEND_BUTTON_XPATHS)
            raise TimeoutException(
                "media send button was not found. The image preview may be open, but WhatsApp's "
                f"send button did not match known selectors or bottom-right preview coordinates. "
                f"Tried CSS: {css}. Tried XPath: {xpaths}."
            ) from exc

    def _press_enter_to_send(self, target: Any | None = None) -> None:
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys

        if target is not None:
            try:
                target.click()
                target.send_keys(Keys.ENTER)
                return
            except Exception:
                LOGGER.debug("Could not send Enter to focused media caption target; falling back to ActionChains.")
        ActionChains(self._require_driver()).send_keys(Keys.ENTER).perform()

    def _send_media_preview(self, by: Any, *, enter_target: Any | None = None) -> None:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.support.ui import WebDriverWait

        LOGGER.info("Sending media preview with Enter key.")
        self._press_enter_to_send(enter_target)
        time.sleep(1.5)

        if self._is_media_preview_open():
            positioned_button = self._find_send_button_at_preview_position()
            if positioned_button is not None:
                LOGGER.info("Media preview is still open; clicking bottom-right send button fallback.")
                self._click(positioned_button)
                time.sleep(1.5)

        if self._is_media_preview_open():
            LOGGER.info("Media preview is still open; clicking selector-based send button fallback.")
            send_button = self._wait_for_send_button(by)
            self._click(send_button)
            time.sleep(1.5)

        if self._is_media_preview_open():
            LOGGER.info("Media preview is still open; pressing Enter one more time as final send fallback.")
            self._press_enter_to_send(enter_target)
            time.sleep(1.5)

        try:
            WebDriverWait(self._require_driver(), 8).until(lambda _: not self._is_media_preview_open())
        except TimeoutException as exc:
            raise TimeoutException(
                "media preview stayed open after pressing Enter and trying send fallbacks. The image is attached, "
                "but WhatsApp did not accept the send action. Try clicking the black circular send button manually, "
                "then rerun remaining rows."
            ) from exc

    def _wait_for_chat_ready(self, by: Any, contact: Contact) -> None:
        from selenium.common.exceptions import TimeoutException
        from selenium.webdriver.support.ui import WebDriverWait

        def chat_or_error(_: Any) -> bool:
            if self._find_first(by, self.CHAT_BOX_SELECTORS):
                return True
            dialogs = self._require_driver().find_elements(by.CSS_SELECTOR, "div[role='dialog']")
            if dialogs:
                dialog_text = " ".join(dialog.text for dialog in dialogs if dialog.text).strip()
                if "invalid" in dialog_text.lower() or "phone" in dialog_text.lower():
                    raise TimeoutException(f"number may be invalid or not on WhatsApp: {dialog_text}")
            return False

        try:
            WebDriverWait(self._require_driver(), self._action_timeout()).until(chat_or_error)
        except TimeoutException as exc:
            screenshot = self._save_debug_screenshot(contact)
            detail = f"chat did not open; verify the number has WhatsApp. {exc.msg}"
            if screenshot:
                detail += f" Debug screenshot: {screenshot}"
            raise TimeoutException(detail) from exc

    def _save_debug_screenshot(self, contact: Contact) -> str | None:
        driver = self._require_driver()
        try:
            path = Path(f"whatsapp_debug_row_{contact.row_number}.png").resolve()
            driver.save_screenshot(str(path))
            return str(path)
        except Exception:
            return None

    def send_to_contact(self, contact: Contact, *, image_path: str | Path, message_template: str | None) -> BroadcastResult:
        """Open one chat, attach the image, add the caption, and send it."""

        from selenium.common.exceptions import TimeoutException, WebDriverException
        from selenium.webdriver.common.by import By

        driver = self._require_driver()
        image = Path(image_path).expanduser().resolve()
        message = render_message(message_template, contact)

        try:
            if not image.exists():
                raise FileNotFoundError(f"Image file not found: {image}")
            if image.suffix.lower() not in self.IMAGE_EXTENSIONS:
                raise ValueError(
                    "Please use a .jpg, .jpeg, or .png image. WhatsApp can treat formats like .webp as stickers, "
                    "so they are blocked for this image-broadcast flow."
                )

            driver.get(f"https://web.whatsapp.com/send?phone={contact.phone}")
            self._wait_for_chat_ready(By, contact)
            if not self._paste_image_from_clipboard(By, image):
                self._attach_image_from_file_input(By, image)

            caption_box = None
            if message:
                caption_box = self._wait_for_selector(By, self.CAPTION_BOX_SELECTORS, description="media caption box")
                caption_box.click()
                caption_box.send_keys(message)

            self._send_media_preview(By, enter_target=caption_box)
            time.sleep(2)
            return BroadcastResult(contact, True, "sent")
        except (FileNotFoundError, ValueError) as exc:
            return BroadcastResult(contact, False, str(exc))
        except TimeoutException as exc:
            screenshot = self._save_debug_screenshot(contact)
            detail = exc.msg or str(exc) or "WhatsApp controls were not found"
            if screenshot:
                detail = f"{detail} Debug screenshot: {screenshot}"
            return BroadcastResult(contact, False, detail)
        except WebDriverException as exc:
            screenshot = self._save_debug_screenshot(contact)
            detail = f"browser error while sending: {exc.msg or exc}"
            if screenshot:
                detail = f"{detail} Debug screenshot: {screenshot}"
            return BroadcastResult(contact, False, detail)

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
