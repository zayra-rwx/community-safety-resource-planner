# Skills used by this project

| Skill | Author / source | License | What we use it for |
| --- | --- | --- | --- |
| `hallmark-streamlit/` | **Jiatong (Thomas) Yin**, team member. Source repo: [github.com/jiatongy-svg/hallmark-streamlit](https://github.com/jiatongy-svg/hallmark-streamlit), copied at commit `a794afe` | MIT (`hallmark-streamlit/LICENSE`) | Phase 5 Step 2 agent: audits the dashboard for density and readability. Our PORTS instructions are in `hallmark-streamlit/PORTS.md`. |
| `hallmark/` | [Hallmark](https://github.com/Nutlope/hallmark) v2.0.0 by Together AI and contributors, included unchanged in Jiatong's repo | MIT (`hallmark/LICENSE`) | Rules, themes and references that `hallmark-streamlit` reads |

To update, copy `skills/hallmark` and `skills/hallmark-streamlit` from Jiatong's
repo again and keep `PORTS.md`. In Claude Code, run `/hallmark-streamlit audit app.py`.
