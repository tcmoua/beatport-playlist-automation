import os
import re
from datetime import datetime
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

load_dotenv()
USERNAME = os.environ["BEATPORT_USERNAME"]
PASSWORD = os.environ["BEATPORT_PASSWORD"]

LABEL_URL = (
    "https://www.beatport.com/label/black-hole-recordings/72/tracks"
    "?genres=99&page=1&per_page=150"
)


def prompt_track_count(maximum=150):
    """Ask the user how many tracks to add. Loops until input is valid."""
    while True:
        raw = input(f"How many tracks to add? (1-{maximum}, Enter for all): ").strip()
        if raw == "":
            return maximum
        try:
            n = int(raw)
        except ValueError:
            print(f"  '{raw}' isn't a whole number, try again.")
            continue
        if n < 1:
            print("  Must be at least 1.")
            continue
        if n > maximum:
            print(f"  Max is {maximum}.")
            continue
        return n


def reset_modal_state(page):
    """Press ESC twice to close any open modals — known DOM state after a failure."""
    try:
        page.keyboard.press("Escape")
        page.keyboard.press("Escape")
    except Exception:
        pass


def login(page, username, password):
    """Log in to Beatport via the OAuth flow. Assumes we're on a Beatport page."""
    page.get_by_role("button", name="Login", exact=True).click()
    page.wait_for_url(re.compile(r"account\.beatport\.com"))
    page.locator("#username").fill(username)
    page.locator("#password").fill(password)
    page.locator("button[type='submit']").click()
    page.locator('[data-testid="header-button-account-avatar"]').wait_for(state="visible")


def dismiss_cookie_banner(page):
    """Click OneTrust 'Accept All' if banner is present, otherwise no-op."""
    try:
        page.locator("#onetrust-accept-btn-handler").click(timeout=5000)
        page.locator("#onetrust-policy").wait_for(state="hidden", timeout=5000)
        print("Cookie banner dismissed")
    except PlaywrightTimeoutError:
        pass


def open_picker_for_row(page, row):
    """Click the add-to-playlist icon on a track row, return the picker modal locator."""
    button = row.locator('[data-testid="icon-playlist-add"]').locator("xpath=ancestor::button[1]")
    button.click()
    page.get_by_role("button", name="Create playlist").wait_for(state="visible")
    return page.locator('[class*="Modal-style__Container"]')


def create_new_playlist(page, picker, name, private=True):
    """Open create-playlist modal, set name, optionally flip privacy, save."""
    page.get_by_role("button", name="Create playlist").click()
    page.locator("#name").fill(name)

    if private:
        is_public = page.locator("input[name='is_public']")
        if is_public.is_checked():
            is_public.locator("xpath=ancestor::label").click()

    page.locator("button[name='Save']").click()
    page.locator("#name").wait_for(state="detached")
    picker.wait_for(state="hidden")


def add_to_existing_playlist(page, picker, name):
    """Tick the checkbox on the matching playlist row, click confirm, wait for close."""
    matching_row = picker.locator(
        '[class*="Table-style__TableRow"][class*="item-row"]', has_text=name
    ).first
    matching_row.locator("button.select").click()
    picker.locator("button[name='Add to Playlist']").click()
    picker.wait_for(state="hidden")


# --- main ---
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False, args=["--start-maximized"])
    context = browser.new_context(no_viewport=True)
    page = context.new_page()

    page.goto("https://www.beatport.com/")
    login(page, USERNAME, PASSWORD)
    print(f"Logged in. Current URL: {page.url}")

    dismiss_cookie_banner(page)

    page.goto(LABEL_URL)
    page.locator('[data-testid="tracks-table-row"]').first.wait_for(state="visible")

    rows = page.locator('[data-testid="tracks-table-row"]').all()
    print(f"Found {len(rows)} tracks on the label page")

    count = prompt_track_count(maximum=len(rows))

    playlist_name = f"BH_trance_raw_{datetime.now():%m%d%y_%H%M}"
    print(f"Target playlist: {playlist_name}")

    target_rows = rows[:count]
    failures = []
    for i, row in enumerate(target_rows):
        print(f"--- Track {i+1}/{len(target_rows)} ---")
        try:
            picker = open_picker_for_row(page, row)
            if i == 0:
                create_new_playlist(page, picker, playlist_name, private=True)
                print(f"  Created playlist and added track {i+1}")
            else:
                add_to_existing_playlist(page, picker, playlist_name)
                print(f"  Added track {i+1} to existing playlist")
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}: {e}")
            failures.append(i + 1)
            reset_modal_state(page)
            if i == 0:
                print("  Track 1 (playlist creation) failed — aborting run.")
                break

    successes = len(target_rows) - len(failures)
    print(f"\nDone. Successful: {successes}/{len(target_rows)}")
    if failures:
        print(f"Failed tracks: {failures}")

    input("Inspect Beatport, then press Enter to close...")
    browser.close()
