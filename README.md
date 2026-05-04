# Beatport Playlist Automation — Selenium vs Playwright

A real-world browser automation that logs into [Beatport](https://www.beatport.com/), navigates to a label's track listing, and bulk-adds tracks to a newly-created private playlist. Implemented twice — once in **Selenium WebDriver** and once in **Playwright** — to compare framework idioms on the same workflow.

This is a personal portfolio project, not a tutorial. Both implementations target the live production Beatport site, so the locator strategies, error handling, and timing decisions are calibrated for a real SPA with a sticky cookie banner, dynamically-rendered modals, and an OAuth-based login redirect.

## What the script does

1. Logs in via Beatport's OAuth flow (redirects to `account.beatport.com`, fills credentials, returns).
2. Dismisses the OneTrust cookie banner — leaving it up will silently intercept clicks on track rows further down the page.
3. Navigates to a label's tracks page (default: Black Hole Recordings, trance genre, 150 tracks/page).
4. Prompts the operator for how many tracks to add.
5. For track 1: opens the picker → clicks **Create playlist** → sets a timestamped name → flips the visibility toggle to private → saves. The first track is auto-added during creation.
6. For tracks 2..N: opens the picker → ticks the existing playlist's checkbox → clicks **Add to Playlist** → waits for picker to close.
7. On any per-track failure: presses ESC twice to recover modal state and continues. If track 1 fails (no playlist exists yet), the run aborts.

## Key patterns worth highlighting

### OAuth login with a misleading URL signal

The login button on `beatport.com` redirects to `account.beatport.com` for credential entry, then redirects back. A naive `url_contains("beatport.com")` post-submit check matches the redirect URL **before** authentication completes, because the OAuth `redirect_uri` query param contains the target host string. The reliable signal is a logged-in-only DOM element:

```python
wait.until(EC.presence_of_element_located(
    (By.CSS_SELECTOR, '[data-testid="header-button-account-avatar"]')
))
```

### Cookie banner at track ~39

The OneTrust banner is sticky-positioned at the bottom of the viewport. As the script scrolls down the track list, the banner overlays the playlist-add button on lower rows and Selenium's click registers on the banner instead. Two-part fix:

1. Dismiss the banner explicitly after login (`#onetrust-accept-btn-handler`) and wait for the policy div to become invisible.
2. Before each row's click, scroll the row into the viewport's center so it's never under the banner's footer band:

```python
driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
```

### Idempotent privacy-toggle handling

The "Public/Private" control is a checkbox-with-label pattern. The default state is public (checked), but rather than blindly clicking the label, the script reads the current state and only flips when needed:

```python
if private:
    is_public = driver.find_element(By.NAME, "is_public")
    if is_public.is_selected():
        label = is_public.find_element(By.XPATH, "./ancestor::label")
        label.click()
```

This makes the function safe to call regardless of whether Beatport changes the default in the future.

### Per-track error recovery

A single track failing shouldn't abort the run. Each iteration is wrapped in `try/except`; on failure, `reset_modal_state()` presses ESC twice to close any open picker or create-playlist modal and the loop continues. The exception is track 1 — its job is to *create* the playlist, so if it fails there's nothing for tracks 2..N to add to and the run aborts cleanly.

### Picker-closure as the success signal

Both modals (picker and create-playlist) are mounted dynamically. Rather than polling for visual completion, the script waits for known elements to become stale or hidden:

- After **Save** on create-playlist: wait for the name input to go stale (`EC.staleness_of(name_input)`) and for the picker container to disappear.
- After **Add to Playlist** on existing: wait for the picker container to disappear.

This decouples timing from animation duration and is robust to Beatport's CSS transitions.

## Selenium vs Playwright — what changes

| Aspect | Selenium | Playwright |
|---|---|---|
| Driver setup | `webdriver.Chrome(options=options)` + Selenium Manager auto-resolves chromedriver | `sync_playwright().chromium.launch()` — bundled browser |
| Locator API | `find_element(By.X, "...")` returns a stale-prone WebElement | `page.locator(...)` returns a re-resolving Locator |
| Auto-waiting | None on raw `find_element`; explicit `WebDriverWait + EC.X` | Built-in: `.click()` retries until actionable |
| Wait for hidden | `EC.invisibility_of_element_located` | `.wait_for(state="hidden")` |
| Form fill | `.send_keys()` | `.fill()` (clears first, atomic) |
| Cookie banner timeout | `WebDriverWait(driver, 5).until(...)` + `TimeoutException` catch | `.click(timeout=5000)` + `PlaywrightTimeoutError` catch |
| Same locator strings | Mostly portable — CSS, XPath, IDs all work in both | — |

**Takeaway:** Playwright collapses the wait-then-act pattern into single calls. Selenium is more explicit but also more verbose. The same DOM understanding (which selectors to use, what signals modal-open) carries directly between the two frameworks; that's the value of writing both.

## Setup

### Prerequisites

- Python 3.10+
- A Beatport account (free tier works for playlist creation)

### Selenium

```cmd
cd selenium
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy ..\.env.example .env
# Edit .env with your Beatport credentials
python beatport_playlist.py
```

Selenium 4.x's Selenium Manager auto-downloads a matching chromedriver — no manual driver install required.

### Playwright

```cmd
cd playwright
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
copy ..\.env.example .env
# Edit .env with your Beatport credentials
python beatport_playlist.py
```

`playwright install chromium` downloads the bundled browser binary (one-time, ~150 MB).

## Configuration

Both scripts read credentials from a `.env` file at the script's working directory:

```
BEATPORT_USERNAME=you@example.com
BEATPORT_PASSWORD=your_password
```

The label URL and track-count prompt are at the top of each script. Change `LABEL_URL` to target a different label or genre.

## Repository layout

```
beatport-playlist-automation/
├── README.md
├── .gitignore
├── .env.example
├── selenium/
│   ├── beatport_playlist.py
│   └── requirements.txt
└── playwright/
    ├── beatport_playlist.py
    └── requirements.txt
```

## License

MIT — use, modify, share. No warranty.
