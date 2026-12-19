# Lighthouse accessibility (R5)

Run on 2026-12-19 with Lighthouse 12, mobile form factor, screen 360 × 780 (the R5 phone width), accessibility only.

| Page | Score | Failed checks |
|---|---|---|
| Landing (`#/`) | 100 | none |
| Sign-in (`#/login`) | 100 | none |
| Public share page (`#/share/<link>`) | 100 | none |

The HTML reports are next to this file. Lighthouse runs without signing in, so the signed-in screens were checked
in the browser at 360 px instead: Overview, Projects, Knowledge, Agents, Chat, Evaluation, Analytics, Members,
Audit log and Settings all have `scrollWidth == clientWidth` (no sideways scrolling). Wide tables (Members, Audit
log) and the agent palette scroll inside their own box.

To run it again (Chrome installed, app running on port 3000):

```powershell
npx lighthouse@12 http://localhost:3000/#/login --only-categories=accessibility --form-factor=mobile --screenEmulation.width=360 --screenEmulation.height=780 --chrome-flags="--headless=new" --output=html --output-path=docs\results\lighthouse\sign-in
```
