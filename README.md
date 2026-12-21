# Liverpool Stories

Experimental story feed: Liverpool news from Tribuna in a tap-through format, like Instagram stories.

- `index.html` is the player and the home screen. No build step.
- `stories.json` holds every story: story, slides, slide kind (`text`, `stat`, `quote`, `bars`, `versus`, `table`, `grid`, `line`, `photo`, `embed`). A native app can read the same file.
- `img/` holds cover photos. A story's `image` may also be a full https URL.

Hosted with GitHub Pages from the `main` branch, root folder.

Working rules for adding stories are in `CLAUDE.md`.
