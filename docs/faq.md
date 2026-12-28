# Kee+ FAQ

## Getting started

**What is Kee+?**
A self-hosted notes and to-do app in the spirit of Google Keep. One small
container on your own machine (a NAS, a home server, a Raspberry Pi)
serves it to your phone and desktop browser. There's no account, no cloud
and no tracking (long links are shortened through is.gd unless you turn
that off; see [Your data](#your-data)).

**Can I try it before installing?**
Yes, in the [live demo](https://blafusel.github.io/kee-plus/). It's the
real app with made-up notes, running entirely in your browser. Nothing you
type leaves your device, and Reset starts over.

**What do I need to run it?**
Docker, or Python 3 with nothing else installed. There is no build step
and there are no dependencies. See [Quick start](../README.md#quick-start).

**How do I put it on my phone's home screen?**
- **iPhone:** open the HTTPS address in Safari, then Share › Add to Home
  Screen.
- **Android:** open it in Chrome, then use the menu › Add to Home screen
  (or Install app).

It then opens full screen like a native app.

**Why does the setup recommend Tailscale?**
Kee+ has no login. Anyone who reaches the port can read and edit every
note. `tailscale serve` gives it an HTTPS address that only your own
devices can open, at home and away, without opening anything to the
internet. HTTPS is also what enables reminder alerts and instant app
starts. See [Access over Tailscale](../README.md#access-over-tailscale).

## Notes and organising

**What's the difference between categories and Keep's labels?**
A note has one category. Each category gets:
- its own sidebar view
- a shortcut key
- a colour and an icon
- optional sub-categories, one level deep (*Travel › Lisbon*)

Tags still work as plain `#words` in the text, and search finds them.
In the search box, `#` and a few letters also list the matching
categories: pick one (↑/↓, then Tab or Enter) to search inside it.
The same works while writing a note: `#` and a few letters in the title,
text or a list item list the categories, and picking one files the note
there and removes the `#word`. When nothing matches, the list offers to
create the category.

**How do I file a note in a category?**
Any of these:
- Open the palette (the paint-palette button under the note) and pick the
  category.
- Write the note inside that category's view; it joins automatically.
- On desktop, drag the note onto a sidebar entry.

**How do I make a new category or sub-category?**
Type the name in the palette's "New category" field. `Garden/Herbs` makes
*Herbs* under *Garden*, and creates *Garden* too if it doesn't exist yet.
Settings › Categories manages them all: rename, recolour, icon, order, and
drag to nest.

**Can I change the order of my notes?**
Yes. With a mouse, drag a note between two others. The sort switches to
"Custom", which syncs to your other devices. You can also sort by date
created, last edited, title or category, with or without grouping by
category.

**Does Kee+ support formatting?**
Text notes support bold, italic, underline, strikethrough and two heading
sizes. Settings › General picks the editor per device:
- **Rich text** shows the formatting as you type.
- **Markdown** keeps the marks visible.

List items and titles stay plain.

**Can checklists have sections?**
Yes. Type `# ` at the start of an item to make it a heading, such as
*Fruit* or *Dairy* on a shopping list. The "Under: …" button next to the
new-item field chooses the heading that new items go under, or makes a new
one. Drag items by their handle to move them under another heading. Checked items collect at the bottom, and
**Clear** deletes them all at once.

**I deleted something by mistake. Can I get it back?**
- **Right after deleting:** every delete shows an Undo toast, and
  Ctrl/⌘+Z works too.
- **Later:** deleted notes stay in Trash for 7 days before they are
  purged.

There are no "are you sure?" dialogs.

## Images and files

**What can I attach?**
Images (JPEG, PNG, GIF, WebP), PDFs and text files (.txt, .md,
.markdown; they must be UTF-8). Paste, drop or pick them. Images
are shrunk in the browser before upload. The Attachments view shows
everything as a gallery.

**How do I look through a note's images?**
Click an image to open it full screen inside the app. Step through the
note's images with the arrows, ←/→ or a swipe. On desktop, "Open
original" opens the image in a tab for zooming or saving. PDFs and text
files open in a tab; Markdown shows as plain text there.

**Is there a size limit?**
20 MB per file and 4 GB in total by default (`MYNOTES_MAX_FILE_MB`,
`MYNOTES_QUOTA_MB`). Uploads also stop when the disk has less than 1 GB
free.

## Reminders

**How do reminders work?**
Tap the bell in a note and pick a time: later today, tomorrow morning,
next week, or any date. When it comes due, every device that turned
alerts on gets a notification, even with Kee+ closed. Tapping it opens the
note. The Reminders view lists what's due, upcoming and done.

**How do I turn alerts on?**
Once per device, in Settings › General › Notifications › "Reminder alerts
on this device". Then press "Send a test".
- On iPhone and iPad (iOS 16.4 or later) this works only in the
  home-screen app.
- Alerts need the HTTPS address.

See [Reminder alerts](../README.md#reminder-alerts) for details.

**The test says it was sent, but nothing appears.**
Run `(await navigator.serviceWorker.ready).getNotifications()` in the
browser console on the Kee+ tab.
- **The notification is listed:** Kee+ delivered it, and your desktop is
  hiding it. Check Do Not Disturb and the browser's entry in your system's
  notification settings.
- **On Linux with Firefox:** in `about:config`, set
  `alerts.useSystemBackend` to `false`. Firefox then draws its own popups.

**Do the push services see my notes?**
No. The push carries no content. The app fetches what to show from your
own server.

**Are there repeating or location reminders?**
No, reminders are one-time only.

## Sync and offline

**Does it work without a connection?**
Yes. The app keeps a full copy of your notes on each device and opens
instantly. Changes sync in the background once the server is reachable
again.

**What happens if I edit the same note on two devices?**
The newest edit of the whole note wins, and the other edit is lost. A
note edited on two devices while one is offline is the case to watch.

**I see "New version available".**
The server was updated. Press Reload. Anything you typed meanwhile is
kept and synced after the reload.

**Why does the app start slowly on my phone?**
You are probably using a plain-HTTP address. Over HTTPS a service worker
keeps the app itself on the device, so it starts at once, even offline or
after iOS has closed it. Over HTTP every launch waits for the network.

## Your data

**Where are my notes stored?**
In one SQLite file (`data/notes.db`), with attachments in `data/files/`,
both on your server. Nothing is encrypted at rest, so protect the machine.

**How do I back it up?**
Back up a snapshot made with SQLite's online backup, not a raw copy of the
live file. The README has a ready-made
[Synology job](../README.md#backup-on-the-synology-nas) and
[restore steps](../README.md#restore).

**Can I export my notes?**
`GET /api/notes?since=0` returns every note as JSON. The attachment files
are in `data/files/`. See [Export](../README.md#export).

**Can I move my notes over from Google Keep?**
Yes:
1. Export Keep with Google Takeout and unzip it.
2. In Settings › Import, pick the `Takeout/Keep` folder (on a phone,
   select all its files).

Images, lists, colours, pins, archive state and dates come along, and
labels become `#tags`. Importing the same export again skips what's
already there.

**Does anything leave my server?**
Only one thing, and only if you leave it on: long links. With
Settings › General › "Shorten long links" on (the default), the server
sends each public link of 40 characters or more to
[is.gd](https://is.gd) once and puts the short link in the note in its place. The original
is kept with the note (not shown), so it isn't lost if is.gd ever shuts
down.
Links to your own network (IP addresses, `nas:5000`, `.local`, `.lan`,
`.ts.net` and the server's own names) are never sent. Turn the setting
off on a device and that device shortens nothing; links already
shortened stay short. (Reminders also go
through Apple's, Google's or Mozilla's push service, but carry no note
text.)

## Limits

**Can I share notes with other people?**
No. Kee+ is a single-user app for a trusted network. There are no
accounts, no sharing and no login.

**What doesn't it do that Keep does?**
- repeating and location reminders
- sharing notes
- drawings, voice notes and text recognition in images
- native apps and a login

**Can I open it to the internet?**
Don't. With no login, anyone who finds the address could read and change
every note. Use Tailscale or another VPN. See
[Security](../README.md#security).
