'use strict';
// "What's new" (the button next to the app name, app.js): the latest
// user-facing releases, newest first, in plain words. Add an entry at the top
// with every release that changes what the user sees or can do (feat, and
// fixes worth knowing), and keep the last 5. Declarations only; loads before
// app.js. The version ties to the GitHub release tag (v<v>).
const WHATS_NEW = [
  {
    v: '1.32.0', date: '2026-12-28', title: 'Attach text files',
    lines: [
      'Notes can now hold .txt and .md files as well as images and PDFs.',
      'Click one to read it in a new tab. Text files must be UTF-8.',
    ],
  },
  {
    v: '1.31.0', date: '2026-12-27', title: 'What\'s new',
    lines: [
      'This list: the sparkle button next to the app name shows the latest changes to Kee+ and the four before them.',
      'A dot on the button means there is something you haven\'t seen yet.',
    ],
  },
  {
    v: '1.30.0', date: '2026-12-27', title: 'Choose where new list items go',
    lines: [
      'In a checklist with headings, the "Under: …" button next to the new-item field picks the heading that new items go under.',
      'Pick "No heading" for the top of the list, or "New heading" to start a new group.',
    ],
  },
  {
    v: '1.29.0', date: '2026-12-26', title: 'File a note with #word',
    lines: [
      'Type # and a few letters in a note\'s title, text or list items to list matching categories; Tab, Enter or a click files the note there.',
      'With no match, the list offers to create the category.',
    ],
  },
  {
    v: '1.28.0', date: '2026-12-19', title: 'Add notes from other apps',
    lines: [
      'Scripts and app launchers can now add notes, with a category and pinned, without opening Kee+.',
    ],
  },
];
