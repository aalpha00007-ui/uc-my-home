"""Opens each live Streamlit app in a real browser and wakes it if it has gone to sleep.

Free Streamlit Community Cloud apps sleep after about 12 hours without a visitor, and a plain HTTP request
does not wake them: someone has to open the page and press "Yes, get this app back up!". The GitHub Action in
.github/workflows/keep-awake.yml runs this every 6 hours so evaluators never land on the sleep screen.

Run by hand:  python scripts/keep_awake.py  [url ...]
"""
import re
import sys
import time

from playwright.sync_api import sync_playwright

APPS = ["https://uc-my-home.streamlit.app/", "https://uc-discovery.streamlit.app/"]
WAKE = re.compile(r"get this app back up", re.I)


def app_is_up(page) -> bool:
    """True once the Streamlit app has drawn some content, in the page or in its iframe."""
    for frame in page.frames:
        try:
            if frame.locator('[data-testid="stApp"] [data-testid="stMarkdownContainer"]').count():
                return True
        except Exception:
            pass
    return False


def wake(page, url: str, wait_s: int = 240) -> bool:
    page.goto(url, wait_until="domcontentloaded", timeout=90_000)
    page.wait_for_timeout(8_000)
    pressed = False
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if app_is_up(page):
            print(f"up:     {url}" + ("  (was asleep, woken)" if pressed else ""))
            return True
        button = page.get_by_role("button", name=WAKE)
        if not pressed and button.count():
            print(f"asleep: {url}  -> pressing the wake-up button")
            button.first.click()
            pressed = True
        page.wait_for_timeout(5_000)
    print(f"FAILED: {url} did not load within {wait_s} s")
    return False


def main(urls: list[str]) -> int:
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for url in urls:
            page = browser.new_page()
            try:
                ok = wake(page, url) and ok
            except Exception as e:  # keep going with the other apps
                print(f"FAILED: {url}: {e}")
                ok = False
            page.close()
        browser.close()
    return 0 if ok else 1          # a failed run makes GitHub email the repo owner


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or APPS))
