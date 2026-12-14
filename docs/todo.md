# To do

- Check the image viewer on the iPhone home-screen app: swipe between
  images, the Back gesture and Close (only tested in headless Chromium
  with touch emulation).
- Check the `#` category list in the search box on the iPhone: above the
  bottom search bar with the keyboard open, and a tap picks (only tested
  in headless Chromium).
- After every device has reloaded to v1.24.4 or later, check the server
  for new title-only copies of notes (the closed-editor bug): none should
  appear after 2026-12-13.
- Check the "Archived" chip next to a long category tag on a phone with
  3 cards per row (only desktop was tested).
- Server input hardening (security review 2026-11-27, all confirmed on a
  test server; each needs network access to the port):
  - `Infinity`/`NaN` in a synced note is stored and returned, and every
    client's `JSON.parse` then fails, so sync stops on all devices. Reject
    with `json.loads(..., parse_constant=...)` and `allow_nan=False`.
  - A negative `Content-Length` on `POST /api/sync` passes the size check
    and `rfile.read(-1)` reads without limit; a non-numeric one raises
    outside the `try`.
  - `updatedAt: NaN` drops the connection and leaves a half-applied
    transaction on the shared connection; a huge `updatedAt` (`9e18`)
    locks a note against every later edit. Require a finite value with a
    cap, and roll back on exception.
  - Add `X-Frame-Options: DENY` / `frame-ancestors 'none'` (clickjacking).
  - `CSS.escape()` the id in `.card[data-id="${id}"]` selectors; check
    `f.id` against the file id format in `fileUrl`.
- Headless UI checks are scratch scripts and were lost when the scratchpad
  was cleared. Consider keeping a small set under `tools/` (they must only
  ever target a local test server).
