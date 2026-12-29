'use strict';
// "What's new" (the button next to the app name, app.js): the latest
// user-facing releases, newest first, in plain words. Add an entry at the top
// with every release that changes what the user sees or can do (feat, and
// fixes worth knowing), and keep the last 5. Declarations only; loads before
// app.js. The version ties to the GitHub release tag (v<v>).
const WHATS_NEW = [
  {
    v: '1.34.0', date: '2026-12-29', title: 'Link notes with @link',
    lines: [
      'Type @link in a note, then a few words: a list of matching notes opens. Pick one to put a link to it in the note.',
      'The link shows as a pill with the note\u2019s title; click or tap it to open that note.',
      'The note window then has tabs: the note you came from first, then every note it links to.',
      'New @ and link buttons under each note add a date, a time or a link at the end of the note.',
    ],
  },
  {
    v: '1.33.0', date: '2026-12-28', title: '@ commands for dates and times',
    lines: [
      'Type @ in a note for a list of commands: @today types today\u2019s date (12/28/2026), @now the time (03:45pm).',
      'Also @datetime, @tomorrow, @yesterday, @day, @week, @month and @iso. Letters narrow the list; Tab, Enter or a tap picks.',
      'The sidebar shortcuts list shows them too. Switch them off in Settings › General › "@ commands".',
    ],
  },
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
];
