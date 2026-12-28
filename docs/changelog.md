# Changelog

Newest first. Each entry: what changed, why, and how to revert it. "Revert"
means `git revert <commit>` unless it says otherwise. Per-device settings
live in each browser's localStorage, so reverting code never touches notes.

## 2026-12-28

- **Text files as attachments.** `.txt`, `.md` and `.markdown` files
  can be attached like PDFs: a file tile in the editor, a link on the
  card, a tile in Attachments, and a click opens them in a tab. Text has
  no magic bytes, so the server (`files.py`, `TEXT_EXT`) goes by the
  name and stores the file only if its whole body is UTF-8 without NUL
  bytes (checked while streaming); anything else is 415, as before. Both
  types are served as `text/plain; charset=utf-8` with
  `default-src 'none'; sandbox`, so a file never renders as HTML. The
  demo worker does the same. Why: keep notes, logs and READMEs with a
  note. Revert: the commit; text files already stored stay on disk and
  are served by the old code with their stored type.

## 2026-12-27

- **"What's new" button.** A sparkle button right of the app name
  (`#newsBtn`) opens a popup (`#newsMenu`) with the latest release on top
  and the four before it, in plain words, from the new
  `public/whatsnew.js` (`WHATS_NEW`, kept by hand, one entry per
  user-facing release). A dot shows on the button until this device has
  opened it since the newest entry (`mn.newsSeen`, per device). The
  brand is 48px narrower on desktop to make room; on phones with the
  bottom search bar the brand no longer stretches, so the button sits
  next to it. Why: see what changed after an update without reading
  the repo. Revert: the commit; `mn.newsSeen` left behind is harmless.

- **Pick the heading new list items go under.** In a list with
  headings, the Heading button next to the new-item field becomes
  "Under: <heading> ▾" (`.li-under`). Its list (`headMenu`,
  `underOpen()` after the `#word` list code) offers "No heading" (above
  the first heading), each heading (the end of its group) and "New
  heading" (one at the end, focused, which then becomes the target).
  The choice is per editor (`Editor.under`), not saved, and goes back to
  the end of the list when another note opens. Keyboard: Tab to the
  button, Enter/Space opens, ↑/↓, Enter/Space/Tab picks and focuses the
  new-item field, Esc closes the list before the note. A list without
  headings keeps the plain Heading button. Why: adding items to the
  right group without dragging them there afterwards. Revert: the
  commit; notes are unchanged.

## 2026-12-26

- **`#word` in a note picks its category.** Typing `#` and a few
  letters in the title, text or a list item (both editors, rich text
  and Markdown) lists the matching categories at the cursor
  (`#edCats`, `edCatsUpdate()` after the search box code). ↑/↓ and
  Tab/Enter or a click give the note that category and take the
  `#word` (and one space) out of the text through `execCommand`, so
  the field's Undo brings it back. `main/sub` matches a sub-category.
  When nothing matches, a "Create category" row (not highlighted until
  ↓/↑, so Enter after an unknown `#tag` still makes a new line) adds it
  through `addCategory()`. Esc closes the list before the note; the
  composer's outside-click close ignores clicks in the list. The sidebar
  shortcuts list gains "#word: Pick a category (note or search)". Why: filing
  a note without the mouse. Revert: the commit; notes keep their
  categories.

## 2026-12-19

- **Add notes from scripts: `POST /api/notes`, `GET /api/categories`.**
  `POST /api/notes {title?, body?, items?, category?, pinned?}` builds a
  note on the server, like the app's `createNote()` (`items` makes a
  checklist), and stores it through `sync()`, so every device gets it at
  its next sync. `category` is a name, `Main/Sub` or `Main › Sub`,
  resolved against the settings record; unknown or ambiguous names are
  refused and nothing creates categories. It needs `X-Mynotes: 1`.
  `GET /api/categories` lists the categories in the app's order. Why: a
  Noctalia launcher plugin (separate repo, `kee-plus-noctalia`) adds
  notes, and it shouldn't have to copy the client's note model to use
  `/api/sync`. Revert: the commit; notes added through it stay.

## 2026-12-14

- **Short links replace the long ones in the note text.** Once is.gd
  has a short link for a long one, the note's title, text and list
  items get the short link instead, on every device and in existing
  notes; the original is kept in the synced, hidden `note.longLinks`
  (`{short: original}`). Notes open in an editor wait until closed;
  trashed and deleted notes are left alone; `editedAt` doesn't move
  (new `keepEdited` argument of `updateNote`). Why: the owner wants
  only the short link in the note ("a lot cleaner"). Revert: the
  commit; notes already changed keep their short links, and the
  originals can be put back from `longLinks`.

- **Long links show as short is.gd links.** A link of 40 characters or
  more shows on cards and in the editor's link list as its is.gd short
  link, and still opens the original (tooltip too); the note text keeps
  the full address. The server (`shorten.py`, `POST /api/shorten`) asks
  is.gd once per link and caches the answer in the `short_links` table
  for every device; each device also keeps `mn.shortMap`. Links to the
  local network (IP addresses, single-label names, `.local`, `.lan`,
  `.ts.net`, `MYNOTES_HOSTS`) and links with credentials are never sent.
  Per-device setting Settings › General › "Shorten long links"
  (`mn.shortLinks`, default on). Why: the "Maxi Climber" note's
  600-character link covered 57% of its card, and a click on a card link
  opens the link, so the note seemed impossible to open. First feature
  that sends note content (a link) to a third party. Revert: the commit;
  the `short_links` table can stay or be dropped.

## 2026-12-13

- **`#` in the search box suggests categories.** Typing `#` and letters
  lists the matching categories under the box (above it with the phone
  search at the bottom): names starting with the letters first, then
  names containing them. ↑/↓ move, Tab, Enter or a click picks: the
  `#word` leaves the text and the category's view opens, so its chip
  shows and the rest of the text searches in it. Esc closes the list.
  Left unpicked, `#word` stays plain search text (it still finds
  `#tags`). Why: owner request. Revert: the `#searchCats` list in
  `index.html`, its rules in `app.css`, and the `searchCats` block plus
  the `updateSearchCats()` / `searchCatsKey()` / `closeSearchCats()`
  calls in `app.js`.

- **Fix: closing a note no longer leaves copies behind.** A closed modal
  editor kept the last note's title and text in its fields while its
  draft was reset, so a late `input` event (iOS commits autocorrect or
  dictation after the tap that closed the note) created a new note from
  them: 22 title-only copies of notes appeared between 2026-12-06 and
  2026-12-13. 21 were moved to Trash through the sync API; one
  (`9d8ce613`, "gartner-cpp-create ideas") stays, since its text exists
  in no other note. `Editor.close()` now empties the
  fields in both editors, and the modal ignores input while hidden. Why:
  owner saw duplicate notes. Revert: the `this.fill()` moved out of the
  `inline` branch in `close()`, and the `modal.hidden` guard at the top
  of `onInput()`.

- **Escape empties the search** when no note, menu or palette is open,
  like the search box's x, wherever the focus is (before, only with the
  focus in the box). In a category view the view stays. Why: owner
  request. Revert: the `if (query) return clearSearch()` line in the
  global keydown handler in app.js.

## 2026-12-10

- **FAQ.** `docs/faq.md`, linked from the top of the README: setup,
  categories, images, reminders, sync, data and limits. Why: owner
  request. Kept in the repo, not a GitHub wiki, so it is versioned with
  the code, mirrored on Gitea and covered by the publish scan. Revert:
  delete `docs/faq.md` and the "Questions? See the FAQ" line in the
  README.

## 2026-12-04

- **README and screenshots refreshed.** New shots of a reminder on a
  checklist (`reminder-desktop.png`) and the image viewer
  (`viewer-desktop.png`), taken by `tools/screenshots.mjs`; the others
  regenerated. The Keep comparison gains Reminders and Checklists rows;
  Clear and the app-shell service worker are described. Why: owner
  request before the GitHub release. Revert: docs only; restore README
  and `docs/screenshots/` from `46b96bc`, and drop the two new scenes at
  the end of `screenshots()` in `tools/screenshots.mjs`.

- **Image viewer steps through a note's images, on desktop too.** An
  image in a note opens in the in-app full-screen viewer on every device
  (desktop used to open a new tab per image), with previous/next arrows,
  ←/→ and Home/End, a swipe on touch and a "2 / 5" counter. Desktop has
  "Open original" for a tab. PDFs still open in a tab. Why: owner request.
  Revert: `openViewer`/`showAt` and the image branch of `Editor.onClick`
  in app.js, the new `#viewer` buttons in index.html, the `.vw-*` rules.
- **Turn on alerts gives up after 10 s.** Without a service worker (a
  private window, or Firefox deleting site data on close) "Turn on" waited
  forever; it now says why. Why: found while debugging Firefox alerts on
  Linux (the cause there was the desktop not showing Firefox's
  notifications). Revert: the `Promise.race` in `registerPush()`.
- **Reminders.** The bell in a note sets a one-time reminder; when it
  comes due, every device that turned alerts on gets a Web Push
  notification (even with Kee+ closed; on iPhone only in the home-screen
  app), and the open app shows a toast. Cards show the time, a Reminders
  view lists due, upcoming and done ones. Server: `push.py` (index table,
  scheduler thread, VAPID signing in pure Python, push routes). Why: owner
  request. Revert: notes keep their `reminder` field, which older code
  ignores. Drop `push.py` (and its lines in server.py and the
  Dockerfile), the reminders section and bell in app.js, and the
  push/notificationclick handlers in sw.js. Subscribed browsers stop
  getting pushes once the server stops sending; the tables can stay.
- **Clear checked items.** The "N checked items" line in a list note has
  a Clear button that deletes the checked items, and headings whose items
  were all checked, with Undo. Why: owner request. Revert: the
  `cleardone` case and the `.li-clear` button in app.js, its rules in
  app.css.
- **Instant relaunch (app-shell service worker).** Over HTTPS (tailscale
  serve) a service worker (`public/sw.js`) serves the page and its files
  from a cache and updates them in the background, so a relaunch after iOS
  killed the app draws at once, even offline. `index.html` now carries its
  version (`app-v` meta); the server refuses sync writes from a page whose
  version differs, and the first launch after a deploy reloads itself.
  Why: a long dark screen when returning to the app on the phone. Revert:
  **don't just delete `sw.js`**: an installed worker whose script 404s
  keeps serving its cache. Replace `public/sw.js` with a worker that
  deletes its caches and unregisters (`self.registration.unregister()`
  in `activate`), deploy, then remove the registration from app.js later.
  The `v` check in `do_POST` and the `app-v` meta can stay.

## 2026-12-02

- **Gzip.** The server gzips the app's text files and JSON responses over
  1 KB when the browser accepts it. A first sync of 1,600 notes drops from
  ~740 KB to ~86 KB. Why: Lighthouse cold load on simulated mobile scored
  77 (LCP 6.5 s), now 97 (2.2 s). Revert: `send_head`, the gzip branch in
  `send_json` and the `GZIP_*` constants in server.py.
- **Accessibility fixes.** The phone "Take a note…" button text is a bit
  darker (4.38:1 was under 4.5:1); group counts lost their 0.7 opacity
  (2.73:1); the brand button's accessible name now includes its visible
  title. Why: Lighthouse accessibility audit. Revert: the `.bottom-take`
  and `.group-n` rules in app.css, `#brand` in index.html.

## 2026-11-29

- **Images take no clicks while selecting.** In select mode a click on a
  card's image selects the card, and browser-extension hover overlays on
  images no longer start. Why: clicks on images missed the card. Revert:
  the `body.selecting .c-media, .c-img` rule in app.css.
- **GitHub link in Settings.** A line under every Settings tab links to
  the public repo (`.set-about`). Why: owner request. Revert: the
  `set-about` paragraph in `settingsEl` and its rules in app.css.
- **Collapsed sidebar peeks open.** With the sidebar collapsed (mini),
  resting the mouse on it (0.15 s) or dragging notes onto it opens it at
  full width over the board until the mouse leaves or the drag ends. The
  board and top bar stay put and the stored mini setting is unchanged.
  Why: owner request; the mini sidebar had no names and was a poor drop
  target. Revert: `setPeek()` and its listeners in app.js, the peek
  rules and `--main-w` in app.css.

## 2026-11-28

- **Sidebar top stays in place.** Notes, Find category, Pinned and
  Bookmarks sit in `#navTop`, which sticks to the top of the sidebar
  while the categories scroll, with a border below. Settings › General ›
  Sidebar › "Keep the top of the sidebar in place" (`mn.navTopPin`, per
  device, default on); off, the wrapper is `display: contents` and the
  sidebar scrolls as before. Dragging a note centres its category in the
  part below the block. Why: owner request; the views were out of reach
  in a long list. Revert: the `.nav-top` rules in app.css, `navTopBox`
  in app.js and the wrapper in index.html.
- **Category sort layout tries reverted.** Two attempts to keep a
  category's cards together under the Category sort were reverted at
  the owner's request: dealing cards across the columns in turn
  (`7672ae0`, v1.15.1: a column of one category next to a column of the
  next) and real rows without masonry (`c58c532`, not what was asked).
  The board is plain masonry for every sort again.
- **"Pinned" chip in the search bar.** In the Pinned view the search box
  shows a "Pinned" chip (pin icon) like a category's, and a search there
  finds only pinned notes (archived included); × or Backspace in an
  empty box widens it to every note. Before, a search in Pinned searched
  everything. Revert: the `pinned` branch in `updateSearchChip()` and
  `view === 'pinned' && !n.pinned` in `render()`.
- **"Category" sort.** The sort menu has a flat Category sort: notes in
  the Settings category order (subs after their main), notes without a
  category last, newest first inside each; it works without "Group by
  category" and keeps card tags. Key `cat`, since a stored `category`
  (the old sort) still becomes grouping. Revert: the `cat` entry in
  `SORTS` and `catRank()`; a stored `cat` then falls back to Date
  created.
- **"Take a note…" in Pinned.** The Pinned view had no composer. It now
  has one, and a note started there (composer, Ctrl/⌘+Enter, phone
  modal, `openNew()`) starts pinned, so it stays in the view once it
  closes. Revert: `pinned` in `draftLook()` and `view === 'pinned'` in
  `render()` (composer) and `openNew()`.
- **Find field in the category palette.** "Find category" at the top of
  the palette filters it by name, like the sidebar's; Enter picks the
  first match, ↓ moves into the list, Esc clears it. With a mouse it has
  focus on open (it was the "New category" field). Why: long category
  lists. Revert: `palFind`/`filterPalette()` in app.js, `.pal-find` in
  app.css.

## 2026-11-27

- **Bookmarked categories** (v1.13.0, `b81275f`). A Bookmarks section in
  the sidebar under Pinned lists bookmarked categories in category order
  (subs as `Main › Sub`), working like normal entries (click, counts,
  keys, drop targets). Toggled from a sidebar entry (hover, mouse only)
  or a Settings › Categories row; synced as `settings.catStars`; can be
  switched off in Settings › General › "Show in the sidebar". Why: quick
  access to often-used categories. Revert: `git revert b81275f`; the
  stored `catStars` list is then ignored.
- **Search results group by category** (v1.12.0, `bf386bc`). "Group by
  category" and "Sub-categories too" used to be ignored while a search
  was typed; results now group like Notes, under a result-count label.
  Saved folds are ignored in search so a fold never hides a match; folds
  made while searching (`searchFolds`) end with the search. Why: owner
  wanted sort/group to apply to results. Revert: `git revert bf386bc`
  (also reverts the Archived chip), or put `&& !q` back on `groupByCat`
  in `render()`.
- **"Archived" chip on archived notes** (v1.12.0, `bf386bc`). Search
  results and category views include archived notes, which looked like
  live ones. A dashed chip next to the category tag (`.c-arch`, in the
  new `.c-tags` wrapper) says so; the Archive view hides it. Revert: the
  `tags` line in `card()` and the `.c-tags`/`.c-arch` rules in app.css.
- **Card buttons clickable over the category tag** (v1.11.1, `f35cf62`).
  On hover the tag faded to `opacity: 0`, which made it a stacking
  context painted above `.c-actions` in the same grid cell, so it took
  their clicks. `.c-actions` now has `z-index: 1` and the hidden tag is
  click-through. Revert: `git revert f35cf62`.
- **Security review** (no code change). No XSS or SQL injection found.
  Four server input bugs confirmed; see docs/todo.md.

## 2026-11-26

- **Dragging a note centres its category in the sidebar.** The sidebar
  opens every main's subs during a drag, so the list grows; it now scrolls
  the note's main category and its subs to the middle, and scrolls back
  after the drop. Revert: `centerDragCat()` and `dragSideTop` in app.js.
- **Note counts in Settings › Categories.** Each row shows its live notes
  (`AI · 3 notes · 2 sub`); a main category counts its sub-categories,
  as in the sidebar, and the tooltip splits the two. Revert: the `meta`
  lines in `catRow()`.
- **README: drag-and-drop GIF** (`drag-drop.gif`, scene `gifDragDrop` in
  `tools/screenshots.mjs`) replaces the search-chip still in Categories.
  `screenshots.mjs` takes GIF names after the URL to make only those.
  Revert: restore the `search-chip-desktop.png` line and shot.
- **Online demo on GitHub Pages.** The app runs on a static host with a
  service worker as its server, seeded with the screenshot demo notes;
  `tools/build_demo.py`, `demo/`, `.github/workflows/demo.yml`. Why: let
  people try Kee+ without installing it. Revert: delete those files and
  the README link; turn off Pages in the GitHub repo settings.
- **Removed a real name** from the example text of Settings › Icons ›
  Your words (now "mia"). It is still in Gitea history (`f407ecc`), never
  on GitHub.

- **Category colours and icons.** One palette colour per main
  category, shared by its subs; notes are flat tinted cards with a colour
  strip on top; tags show the category's icon and own name. Settings ›
  Categories: "Icons" (default on) and "Background patterns" (the old
  generated patterns, now in the palette colour; default off). Each main
  category picks a swatch and can be fine-tuned; any category can pick an
  icon (Auto guesses from the name). Why: owner's mock-up; siblings were
  hard to tell apart by shifted hues. Revert: `git revert` the commit; the
  added `swatch`/`tune`/`icon` fields are then ignored and the old h/s/v/c
  values still apply.
- **Main category on card tags.** Settings › Categories ›
  "Show the main category on cards" (synced, default on): a sub's tag
  reads "AI › LLMs". Five more icons (person, cooking pot, cocktail, piggy
  bank, shapes) with name hints. Revert with the same commit.
- **Settings › Icons tab**. Lists every category's icon and
  why it got it, with a picker, and every available icon with its built-in
  words and your own words (synced `settings.iconWords`), so names like
  people's map to an icon without putting them in the public code.
  Revert: `git revert` the commit; stored words are then ignored.
- **Drag and drop in Settings › Categories**. Drag a row by
  its grip to reorder it, or onto a main category to make it a
  sub-category there; mouse and touch. Reordering switches the order to
  Custom. One Undo. Revert: `git revert` the commit.
- **Group by sub-category**. With "Group by category" on,
  each main category's section is split by its sub-categories. Sort menu
  › "Sub-categories too" (per device, default on). Revert: `git revert`
  the commit.
- **README and screenshots reworked**. All screenshots and
  GIFs in dark mode, regenerated from new demo data (sub-categories,
  palette colours, icon words, formatted notes). New sections: categories,
  colours/icons/patterns, icon words, sorting and grouping, formatting and
  shortcuts, Keep import. Revert: `git revert` the commit.

- **Note formatting, Markdown or rich editor** (GitHub v1.6.0). Bold, italic,
  underline, strikethrough and two heading levels in text notes, with
  Ctrl+B/I/U, Ctrl+Shift+X/1/2/0 and buttons in the phone editor. Stored as
  Markdown marks in `body`, so sync, search and older clients see text.
  Settings › General › Note editor picks rich text (default) or Markdown.
  The sidebar shortcuts list gets a second tab with the formatting keys,
  named after the editor in use.
  Why: owner request. Revert: `git revert` the commit; notes keep their
  marks as plain text.

## 2026-11-25

- **New per-device defaults** (`569bdd4`, GitHub v1.5.0). Spacing slider 60 %, the
  sidebar Shortcuts list off, "Start new notes with the title" on.
  Why: the owner's preferred setup on every new device. Only devices that
  never saved the setting change. Revert: `NAV_SPACE.def` back to 100,
  `navHidden()` fallback back to `[]`, `readLS(K.titleFirst, false) === true`
  in `public/app.js`.
- **Pinned has its own sort** (`569bdd4`, v1.5.0). `mn.pinSort` / `mn.pinGroup`,
  starting as the Notes sort. Why: pinned notes are read differently from
  the full list. Revert: drop the `pinned` entry from `SORT_KEYS` and
  `sortScopeOf()` in `public/app.js`; the stored keys are then ignored.
- **Uploads work over HTTPS** (`2ce9ecd`, GitHub v1.4.1). `files.py`
  compared Origin with `http://` + Host, so behind `tailscale serve` every
  attachment got 403 (looked like "pasting images doesn't work on the
  iPhone"). The duplicate check is gone; `Handler.parse_request` already
  checks Origin for every write, both schemes. Do not revert: it would
  break attachments on the Tailscale HTTPS address again.
- **Sticky shortcuts list** (`adbe837`, v1.4.0). A long sidebar scrolls
  behind the shortcuts, which have a top divider; "Shortcuts list" in Show
  in the sidebar hides both. Revert: `git revert adbe837`.
- **Find category field, Pinned view, configurable sidebar** (`59e791e`,
  v1.3.0). Find field under Notes (Shift+/), Pinned view across all
  categories, pinned counts `5 (2)`, dragging a note opens every sub and
  shows hidden categories, checkboxes to hide Find, Pinned, Attachments,
  Archive and Trash, General settings regrouped. Revert: `git revert
  59e791e` (revert `adbe837` first).
- **New-category field focused, selection cleared** (`cf297e1`, v1.2.0).
  The palette focuses "New category" with a mouse; setting a category on
  a multi-selection ends select mode. Revert: `git revert cf297e1`.
- **`deploy.sh`** (`2f4a2a4`, v1.1.0). Pull `--ff-only` and rebuild on the
  NAS. Revert: delete the script; deploy by hand as in
  `docs/deploy-synology.md`.
- **Category names scoped per level** (`15dd59b`, v1.1.0). `term` is the
  key, `name` the label; "Misc" can sit under two mains. Rename changes
  the name only. Why: a sub with a main's or another sub's name merged
  into it. Revert: not safe once categories with a `name` exist; they
  would show their keys (`Shopping/Misc`).

## 2026-11-24

- **Sidebar opens a main when viewed** (`8a26dd3`). Revert the commit.
- **Drag re-renders after `dragend`** (`259ca64`). Why: re-rendering in
  `drop` left Chrome's drag hanging until the next click. Do not revert.
- **Resizable sidebar** (`54766b9`). `mn.sideW`, 180–440px. Revert the
  commit.
- **Hide empty categories, size sliders, Alt+↑/↓** (`590e7b9`). Revert
  the commit.
- **Grouped list picker, spring-loaded sidebar** (`571c2f3`). Revert the
  commit.
- **Rename categories, subs sorted A–Z** (`f29362b`). Revert the commit
  (after `15dd59b`, which changed rename).
