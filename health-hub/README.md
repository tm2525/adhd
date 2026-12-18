# Health Hub

A phone app (installable web app) that puts your Oura, Apple Health, Apple Fitness and TrainingPeaks data in one place.

- **Today:** one screen per day with readiness, sleep, HRV, resting HR, steps, active energy, exercise, training time, TSS, form, weight and more, each labelled with its source and compared with your 30-day average, plus that day's workouts.
- **Trends:** a chart per metric over 2 weeks to all time. Where two sources measure the same thing you can switch between them.
- **Insights:** analytics worked out on the phone: the last 7 days against your normal, a recovery check against your own 30-day range, training load, relationships between measures (for example training and next-night HRV), day-of-week averages, consistency and bests.
- **Workouts:** every session from all sources, filterable by source, including planned TrainingPeaks workouts.
- **Sources:** connect, import, back up, export CSV, erase.

No build step, no dependencies, no server. Everything is stored on the phone (IndexedDB); nothing is uploaded.

## How each source gets in

| Source | How | Why |
|---|---|---|
| Oura | Signs in to Oura and syncs from the Oura API each time the app opens, through a small relay you own. Can also import an Oura export file. | Oura has a public API, but it refuses requests sent straight from a web page (checked 17 Dec 2026: no cross-origin permission for other sites). [`oura-relay-worker.js`](oura-relay-worker.js) is a free Cloudflare Worker that passes the requests on; setup steps are in the app. |
| Apple Health + Fitness | Import `export.zip` from the Health app (profile picture → Export All Health Data). Fitness workouts and activity rings are in that file. | Only native App Store apps can read HealthKit; a web app cannot. Re-import whenever you want it refreshed. |
| TrainingPeaks | Import the Workout Summary and Metrics CSVs from Settings → Export Data. | TrainingPeaks' API is for approved commercial partners only, not personal use. |

**Quick daily update without exporting:** the Apple card also has an Apple Shortcut route. You build a small Shortcut once (steps are in the app); it copies the last week of daily Health totals, and you paste them into Health Hub. It covers steps, energy, exercise, distance, resting HR, HRV, weight, VO2 max, blood oxygen and respiratory rate, plus Fitness workouts (date, type, duration and, where offered, distance and energy). Sleep is not included.

**Automatic delivery:** the relay also has a private drop box. The Shortcut can POST its text to `<relay>/inbox/<key>` (the app shows the exact address, with a key made on the phone), and the app collects the latest delivery each time it opens. With a daily automation in the Shortcuts app this needs no taps. The delivery is kept in the relay owner's Cloudflare account for up to 30 days. The relay with the drop box is the `oura-relay` Worker project in the owner's Cloudflare account; [`oura-relay-worker.js`](oura-relay-worker.js) here is the simpler Oura-only version.

Details worth knowing:

- **Steps and energy** are counted by both iPhone and Watch. The app takes the highest single device per day instead of adding them, and uses the Activity-ring totals for active energy, exercise and stand when present.
- **Sleep** from Apple Health is assigned to the day you wake up, from the source that recorded the most sleep that night.
- **HRV** differs by source: Oura reports overnight rMSSD, Apple reports SDNN. They are shown separately and never mixed.
- **Fitness / fatigue / form** are computed from TrainingPeaks TSS (42-day and 7-day exponentially weighted averages), so they can differ slightly from TrainingPeaks' own numbers if your export does not go back far enough.
- The same session can appear once per source in Workouts; it is not merged.

## Status

Tested in a phone-sized browser with synthetic Apple Health exports, TrainingPeaks CSVs and a mocked Oura API. **Not yet tested against a real Oura account or real export files**, because that needs your data. Things that may need adjusting after first real use: Oura's browser sign-in flow, the exact column names in TrainingPeaks and Oura CSV exports.

## Install on a phone

With GitHub Pages on (Settings → Pages → deploy from `main` / root), the app is at
`https://<owner>.github.io/<repo>/health-hub/`. In Safari, use Share → **Add to Home Screen**.

For Oura, set the redirect URI of your Oura API application to that exact address (the app shows it with a Copy button).

## Disclaimer

A personal data viewer, not a medical device and not medical advice.
