# CivicPulse AI manual checklist

Open [CivicPulse](http://localhost:5173) and sign in as an officer. The [API health check](http://127.0.0.1:8000/api/health) should show a connected database. The API root has no page. The static `ai_ready` flag does not test the models.

**This instance uses the operational database.** Use existing reports and **Load Saved Analysis** for a read-only walkthrough. Avoid submitting reports, saving notes or changing status. **Run AI Analysis** and **Analyse Again** write the latest snapshot. Older snapshots may reflect the earlier rules.

Start in **AI Intelligence Hub**. Choose a module and select a complaint. The first five modules share the complaint investigation page. Radar has its own map.

## Six checks

- [ ] **AI Photo Identifier** — Open a report with a photograph. Check that the photo appears once and the resident category, AI recommendation, image prediction and text prediction are distinct. Visual cues should be labelled unverified.
- [ ] **Complaint Pattern Finder** — Open two similar reports within 250 m and seven days, with no resolution before the second report. For a pair above threshold, check the links in both directions, distance and elapsed hours. Only fresh results can show a report submitted after the snapshot.
- [ ] **Root-Cause Detective** — Expand the leading hypothesis. Check the supporting and contradictory signals, missing evidence and field checks. A report with too little evidence may have no ranked cause.
- [ ] **Problem Comeback Detector** — Inspect a similar nearby report made at least a day after an earlier resolution. Check the earlier ID, distance and closure date. A shorter gap can indicate reopening. Later reports must never appear as earlier history.
- [ ] **Smart Priority Assistant** — Open Priority Queue. Check descending saved scores, filter by level and compare the live wait with the wait at scoring. Scores at least 24 hours old or affected by nearby changes should leave the ranked list. Open the breakdown.
- [ ] **Civic Risk Radar** — Recompute the 30-day view. Select a hotspot and check total and active reports, categories and attention score. Filter by region or category and reset the map. Fewer than three eligible nearby reports in a group should produce no cluster.

If a suitable example is missing, mark that check as untested. Use the isolated regression suite in the [README](../README.md) for controlled cases.
