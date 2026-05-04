import os
from datetime import datetime
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

load_dotenv()
USERNAME = os.environ["BEATPORT_USERNAME"]
PASSWORD = os.environ["BEATPORT_PASSWORD"]

LABEL_URL = (
    "https://www.beatport.com/label/black-hole-recordings/72/tracks"
    "?genres=99&page=1&per_page=150"
)


def create_new_playlist(driver, picker, name, private=True):
    """Click 'Create playlist' inside an open picker modal, fill in name,
    optionally flip privacy, save. Waits for both modals to close."""
    wait = WebDriverWait(driver, 10)

    # 1. Open the create-playlist modal
    driver.find_element(
        By.XPATH, '//button[normalize-space()="Create playlist"]'
    ).click()

    # 2. Wait for the name input to be ready — signal the create modal is open
    name_input = wait.until(EC.element_to_be_clickable((By.ID, "name")))
    name_input.send_keys(name)

    # 3. Privacy toggle — default is public (checked). Flip only if needed.
    if private:
        is_public = driver.find_element(By.NAME, "is_public")
        if is_public.is_selected():
            label = is_public.find_element(By.XPATH, "./ancestor::label")
            label.click()

    # 4. Save
    driver.find_element(By.CSS_SELECTOR, 'button[name="Save"]').click()

    # 5. Wait for both modals to close — track is auto-added during creation
    wait.until(EC.staleness_of(name_input))
    wait.until(EC.staleness_of(picker))


def add_to_existing_playlist(driver, picker, name):
    """Find a playlist row in the open picker matching `name`, tick its
    checkbox, click 'Add to Playlist', wait for the picker to close."""
    wait = WebDriverWait(driver, 10)

    rows = picker.find_elements(
        By.CSS_SELECTOR, '[class*="Table-style__TableRow"][class*="item-row"]'
    )
    for row in rows:
        if name in row.text:
            # 1. Tick the playlist's checkbox (the wrapper button, not the SVG)
            row.find_element(By.CSS_SELECTOR, "button.select").click()

            # 2. Click the picker's "Add to Playlist" confirm button.
            #    Scoped to picker in case the same button name exists elsewhere.
            picker.find_element(
                By.CSS_SELECTOR, 'button[name="Add to Playlist"]'
            ).click()

            # 3. Picker closes → track is added
            wait.until(EC.staleness_of(picker))
            return

    available = [r.text for r in rows]
    raise RuntimeError(
        f"Playlist {name!r} not found in picker. "
        f"Available rows ({len(rows)}): {available}"
    )


def prompt_track_count(maximum=150):
    """Ask the user how many tracks to add. Loops until input is valid.
    Empty input (just Enter) means 'all of them'."""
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


def dismiss_cookie_banner(driver):
    """Click the OneTrust 'Accept All' button if the banner is present.
    Silently no-ops if the banner never showed or is already dismissed."""
    try:
        WebDriverWait(driver, 5).until(EC.element_to_be_clickable(
            (By.ID, "onetrust-accept-btn-handler")
        )).click()
        # Wait for the banner div to actually disappear before continuing
        WebDriverWait(driver, 5).until(EC.invisibility_of_element_located(
            (By.ID, "onetrust-policy")
        ))
        print("Cookie banner dismissed")
    except (TimeoutException, NoSuchElementException):
        pass


def open_picker_for_row(driver, row):
    """Click the add-to-playlist icon on this row, wait for the picker
    modal to be ready, and return the modal element."""
    icon = row.find_element(By.CSS_SELECTOR, '[data-testid="icon-playlist-add"]')
    # SVG clicks can be flaky — walk up to the wrapping <button>
    button = icon.find_element(By.XPATH, "./ancestor::button[1]")
    # Center the button in the viewport so sticky header/footer overlays
    # (e.g. cookie banner) can't intercept the click
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
    button.click()

    # The "Create playlist" button only exists in the picker modal —
    # use it as our unique "picker is open and interactive" signal
    WebDriverWait(driver, 10).until(EC.element_to_be_clickable(
        (By.XPATH, '//button[normalize-space()="Create playlist"]')
    ))

    return driver.find_element(By.CSS_SELECTOR, '[class*="Modal-style__Container"]')


def login(driver, username, password):
    """Log in to Beatport via the OAuth flow. Assumes we're on a Beatport page."""
    wait = WebDriverWait(driver, 15)

    # 1. Click Login in the main-site header
    wait.until(EC.element_to_be_clickable(
        (By.XPATH, '//button[normalize-space()="Login"]')
    )).click()

    # 2. Wait for the OAuth redirect to the auth subdomain
    wait.until(EC.url_contains("account.beatport.com"))

    # 3. Fill credentials
    wait.until(EC.element_to_be_clickable((By.ID, "username"))).send_keys(username)
    driver.find_element(By.ID, "password").send_keys(password)

    # 4. Submit
    driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()

    # 5. Success signal — the avatar element only renders when logged in.
    #    URL-based check was unreliable (redirect_uri param contained the
    #    target host, so url_contains matched instantly).
    wait.until(EC.presence_of_element_located(
        (By.CSS_SELECTOR, '[data-testid="header-button-account-avatar"]')
    ))


def reset_modal_state(driver):
    """Press ESC twice to close any open picker / create-playlist modals.
    Cheapest reliable way to return to a known DOM state after a failure."""
    try:
        body = driver.find_element(By.TAG_NAME, "body")
        body.send_keys(Keys.ESCAPE)
        body.send_keys(Keys.ESCAPE)
    except Exception:
        pass


# --- main ---
options = Options()
options.add_argument("--start-maximized")

driver = webdriver.Chrome(options=options)

try:
    driver.get("https://www.beatport.com/")
    login(driver, USERNAME, PASSWORD)
    print(f"Logged in. Current URL: {driver.current_url}")

    # Kill the cookie banner before it intercepts clicks deep in the page
    dismiss_cookie_banner(driver)

    # Navigate to the label page
    driver.get(LABEL_URL)

    # Wait for the tracks table to render — at least one row must be present
    WebDriverWait(driver, 15).until(
        EC.presence_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="tracks-table-row"]')
        )
    )

    # Now grab them all
    rows = driver.find_elements(By.CSS_SELECTOR, '[data-testid="tracks-table-row"]')
    print(f"Found {len(rows)} tracks on the label page")

    # Ask the user how many of those to actually add
    count = prompt_track_count(maximum=len(rows))

    playlist_name = f"BH_trance_raw_{datetime.now():%m%d%y_%H%M}"
    print(f"Target playlist: {playlist_name}")

    target_rows = rows[:count]
    failures = []
    for i, row in enumerate(target_rows):
        print(f"--- Track {i+1}/{len(target_rows)} ---")
        try:
            picker = open_picker_for_row(driver, row)
            if i == 0:
                create_new_playlist(driver, picker, playlist_name, private=True)
                print(f"  Created playlist and added track {i+1}")
            else:
                add_to_existing_playlist(driver, picker, playlist_name)
                print(f"  Added track {i+1} to existing playlist")
        except Exception as e:
            print(f"  FAILED: {type(e).__name__}: {e}")
            failures.append(i + 1)
            reset_modal_state(driver)
            # Track 1 creates the playlist — without it, every later track
            # has no playlist to add to. Abort the whole run instead.
            if i == 0:
                print("  Track 1 (playlist creation) failed — aborting run.")
                break

    successes = len(target_rows) - len(failures)
    print(f"\nDone. Successful: {successes}/{len(target_rows)}")
    if failures:
        print(f"Failed tracks: {failures}")

    input("Inspect Beatport, then press Enter to close...")
finally:
    driver.quit()
