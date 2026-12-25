import os
import re
import requests
from playwright.sync_api import sync_playwright

URL = "https://www.hmtwatches.in/mens"
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()

UNAVAILABLE_KEYWORDS = ("coming soon", "out of stock", "sold out", "notify me")


def fetch_in_stock_watches():
    in_stock = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60000)

        # Scroll down to trigger any lazy-loaded products
        for _ in range(5):
            page.mouse.wheel(0, 3000)
            page.wait_for_timeout(1000)

        # Target actual HMT product links (/product-...)
        links = page.locator('a[href*="/product-"]').all()

        for link in links:
            href = link.get_attribute("href")
            if not href:
                continue
            if href.startswith("/"):
                href = f"https://www.hmtwatches.in{href}"

            # Walk up to the nearest card container to read title, price, and stock badge
            card = link.locator("xpath=ancestor::div[1]")
            card_text = card.inner_text().strip()
            if len(card_text) < 10:
                card = link.locator("xpath=ancestor::div[2]")
                card_text = card.inner_text().strip()

            lower_text = card_text.lower()
            if any(word in lower_text for word in UNAVAILABLE_KEYWORDS):
                continue

            # Extract price (e.g., "RS. 11599" or "₹ 2599")
            price_match = re.search(r"(?:RS\.?|₹)\s?[\d,]+", card_text, re.IGNORECASE)
            price = price_match.group(0) if price_match else ""

            # First non-empty line is usually the watch name
            lines = [line.strip() for line in card_text.splitlines() if line.strip()]
            name = lines[0] if lines else href.split("/")[-1]

            if href not in in_stock:
                in_stock[href] = (name, price)

        browser.close()

    return [(name, price, url) for url, (name, price) in in_stock.items()]


def send_telegram(text):
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    for i in range(0, len(text), 4000):
        r = requests.post(
            api_url,
            json={
                "chat_id": CHAT_ID,
                "text": text[i : i + 4000],
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
        r.raise_for_status()


def main():
    watches = fetch_in_stock_watches()
    if not watches:
        send_telegram("HMT Mens: No in-stock watches found.")
        return

    lines = [f"<b>HMT Mens In-Stock ({len(watches)}):</b>\n"]
    for idx, (name, price, url) in enumerate(watches, 1):
        price_str = f" — {price}" if price else ""
        lines.append(f'{idx}. <a href="{url}">{name}</a>{price_str}')

    send_telegram("\n".join(lines))


if __name__ == "__main__":
    main()
