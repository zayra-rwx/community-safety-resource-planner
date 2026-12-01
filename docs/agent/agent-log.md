# Agent decision log (Phase 5, Step 2)

- **Agent / skill:** `hallmark-streamlit` by Jiatong (Thomas) Yin:
  [github.com/jiatongy-svg/hallmark-streamlit](https://github.com/jiatongy-svg/hallmark-streamlit),
  a Streamlit port of [Hallmark](https://github.com/Nutlope/hallmark) (Together AI, MIT).
- **Location in this repo:** `.claude/skills/hallmark-streamlit/` (with its dependency
  `.claude/skills/hallmark/`).
- **Instructions used:** [`PORTS.md`](../../.claude/skills/hallmark-streamlit/PORTS.md)
- **Audit output:** [`hallmark-audit.md`](hallmark-audit.md)

Each row records what the team did with one of the skill's suggestions.

| # | Suggestion | Decision | Why | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Replace middle-dot meta strings (gate 63), e.g. district labels `0182 · Central · near S Flower St` | **Rejected** | The label format is how a manager finds a district in every selector. It is covered by `tests/test_district_labels.py` and `tests/test_app_labels.py`, and the middle dot is what separates code, area and street. Our PORTS rules keep it. | Unchanged in app.py |
| 2 | Score detail as weighted parts (A1) | Pending team review | | |
| 3 | Evidence stat row of four (A2) | Pending team review | | |
| 4 | Overview table default columns (A3) | Pending team review | | |
| 5 | Fewer Overview captions (A4) | Pending team review | | |
| 6 | Remove replaying fade and emoji icon (F2, 30a) | Pending team review | | |
