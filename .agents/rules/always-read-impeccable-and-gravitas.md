---
trigger: always_on
description: Mandatory always-on rule instructing the agent to read and apply both Impeccable and Gravitas skills on every prompt.
---

# Always-On Skill Mandate: Gravitas + Impeccable

On **every user prompt** in this workspace, before planning or editing:

1. **Read & Apply GRAVITAS** (`.agents/skills/gravitas/SKILL.md`):
   - Always follow the 6 invariants (`Ground before mutating`, `Stay in declared scope`, `Completion needs evidence`, `Never exact-retry a failure`, `Satisfy the contract`, `Say what you can't verify`).
   - Also load `.agents/skills/gravitas-python/SKILL.md` for Python/FastAPI/pytest tasks, `.agents/skills/gravitas-typescript/SKILL.md` for Playwright `.spec.ts` work, and `.agents/skills/gravitas-highstakes/SKILL.md` for schema, security, config, or destructive/hard-to-reverse changes.
   - Report only freshly observed post-edit command outputs (`VERDICT: PASS` or `VERDICT: FAIL -- [reason]`).

2. **Read & Apply Impeccable** (`.agents/skills/impeccable/SKILL.md`):
   - Load `.agents/skills/impeccable/SKILL.md` on every prompt so UI quality and mode awareness (`Operate`, `Read`, `Persuade`, `Experience`) are in context.
   - For any frontend, Streamlit dashboard (`dashboard/app.py`), CSS/HTML, SVG/diagram visual, UX copy, or UI review task, execute the Impeccable workflow (`Setup`, command playbook in `.agents/skills/impeccable/reference/`, and `reference/craft-floor.md` immediately before any UI edit), alongside Gravitas's verification gates.
   - Respect `.agents/rules/bw-morph-senior-dev-prompt.md` as an equal hard constraint (e.g., Streamlit calls FastAPI only, strictly read-only SAP posture, no `git commit`/`git push`).
