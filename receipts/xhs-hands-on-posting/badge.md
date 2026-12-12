# Badge snippet — xhs-hands-on-posting

Generated from the actual receipt in this folder (`receipt.md` /
`receipt.json`): static trigger estimate 17/24, 3 lint warnings,
delta not measured.

![skill-ci](badge.svg)

Markdown to paste into a README (adjust the path to where you host
`badge.svg`, or host `badge.json` and use a shields.io endpoint badge):

```markdown
![skill-ci](receipts/xhs-hands-on-posting/badge.svg)
```

Badge text: `skill-ci 17/24 static · 3 warn` — the word "static" is
deliberate: no live model was run. Regenerate with:

```bash
python3 skill_receipt.py check \
  --skill path/to/xhs-hands-on-posting/SKILL.md \
  --tests tests/xhs-hands-on-posting.triggers.json \
  --out-dir receipts/xhs-hands-on-posting
```
