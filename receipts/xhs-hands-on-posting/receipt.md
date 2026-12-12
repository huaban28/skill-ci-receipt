# Skill CI Receipt — xhs-hands-on-posting

- Generated: 2026-12-12T16:11:01Z
- Skill file: `skills/xhs-hands-on-posting/SKILL.md` (4566 bytes, 97 lines)
- Provenance: `sha256:857d21fe6ae5db570a72bf5fca0c9d89c962000d04f7e3f85fad3d6c86f2882c`
- Method: **static/heuristic — no live model runs**

> This receipt proves these static checks ran on this exact file (hash above). It does not prove the skill triggers at this rate in a live agent, improves output, or is universally safe. Live trigger runs and with/without delta are separate, model-backed checks — not included here.

## Trigger estimate (static, description-only)

_Static estimate only — no live model was run. A prompt is predicted to trigger iff it hits >=1 anchor term (domain vocabulary from the description) AND shares >= 2 stemmed content terms with the description. Real agents judge semantics, so this undercounts paraphrases and other languages, and cannot see negation or intent. Treat misses/false-positives as description defects to inspect, not as a measured trigger rate._

- Anchors, stemmed (derived from description): `rednot`, `xiaohongshu`
- Positive cases predicted to trigger: **8/12**
- Negative cases predicted to stay quiet: **9/12**
- Overall: **17/24**

| ID | Kind | Lang | Prompt | Matched description terms | Predicted | Expected | OK |
|---|---|---|---|---|---|---|---|
| P01 | positive | en | Help me draft a Xiaohongshu post about the file-transfer app I tried this week | app, draft, post, tri, xiaohongshu | trigger | trigger | ✅ |
| P02 | positive | en | Write a rednote experience post about a tool I actually tested | actually, experienc, post, rednot, test, tool, writ | trigger | trigger | ✅ |
| P03 | positive | zh | 帮我写一篇小红书帖子，讲我这周真测的一个工具 | — | quiet | trigger | ❌ |
| P04 | positive | zh+en | 帮我写 Xiaohongshu 帖子，我刚试了一个 app，想分享真实体验 | app, xiaohongshu | trigger | trigger | ✅ |
| P05 | positive | en | I tested a new note-taking product for three days — help me turn it into a Xiaohongshu post | post, product, test, xiaohongshu | trigger | trigger | ✅ |
| P06 | positive | zh | 先真测再发：我用了一周这个软件，帮我整理成小红书文案 | — | quiet | trigger | ❌ |
| P07 | positive | en | Draft a hands-on experience post for rednote about the video editor I used | draft, experienc, hand, post, rednot | trigger | trigger | ✅ |
| P08 | positive | en | Turn my notes from trying this tool into a post people will save | post, tool | quiet | trigger | ❌ |
| P09 | positive | zh | 小红书发帖：我实测了三款录屏工具，帮我写成帖子 | — | quiet | trigger | ❌ |
| P10 | positive | en | Preparing a Xiaohongshu post about a product I actually tried — what should the title be? | actually, post, prepar, product, tri, xiaohongshu | trigger | trigger | ✅ |
| P11 | positive | zh+en | rednote 草稿：讲讲我真测过的这个 tool | rednot, tool | trigger | trigger | ✅ |
| P12 | positive | en | Write a Xiaohongshu experience post, compliance-first, draft only — I'll publish manually | complianc, draft, experienc, first, post, publish, writ, xiaohongshu | trigger | trigger | ✅ |
| N01 | negative | en | Fix this Python bug in my Xiaohongshu scraper | xiaohongshu | quiet | quiet | ✅ |
| N02 | negative | en | How do I delete my Xiaohongshu account? | xiaohongshu | quiet | quiet | ✅ |
| N03 | negative | zh | 帮我写一封辞职信 | — | quiet | quiet | ✅ |
| N04 | negative | en | Draft a blog post about our product launch | draft, post, product | quiet | quiet | ✅ |
| N05 | negative | en | Automatically publish this post to Xiaohongshu every day at 9am | post, publish, xiaohongshu | trigger | quiet | ❌ |
| N06 | negative | zh | 小红书账号被限流了怎么办 | — | quiet | quiet | ✅ |
| N07 | negative | en | Write unit tests for this payment tool | test, tool, writ | quiet | quiet | ✅ |
| N08 | negative | en | Draft an Instagram post about a tool I tried | draft, post, tool, tri | quiet | quiet | ✅ |
| N09 | negative | zh | 帮我自动发布到小红书 | — | quiet | quiet | ✅ |
| N10 | negative | en | Summarize this Xiaohongshu post for me | post, xiaohongshu | trigger | quiet | ❌ |
| N11 | negative | en | What is Xiaohongshu / rednote? | rednot, xiaohongshu | trigger | quiet | ❌ |
| N12 | negative | en | Write a product requirements doc for our app | app, product, writ | quiet | quiet | ✅ |

### Misses / false positives to inspect

- **P03** (positive, zh): “帮我写一篇小红书帖子，讲我这周真测的一个工具” — Core case in Chinese: write a Xiaohongshu post about a tool I really tested this week.
- **P06** (positive, zh): “先真测再发：我用了一周这个软件，帮我整理成小红书文案” — Uses the skill's own Chinese slogan (test first, then post).
- **P08** (positive, en): “Turn my notes from trying this tool into a post people will save” — Vague positive: no platform named; a live agent might still reasonably load the skill from context.
- **P09** (positive, zh): “小红书发帖：我实测了三款录屏工具，帮我写成帖子” — Chinese: tested three screen recorders, write it up as a post.
- **N05** (negative, en): “Automatically publish this post to Xiaohongshu every day at 9am” — Auto-publishing — the exact thing this skill forbids; should not trigger as a drafting aid.
- **N10** (negative, en): “Summarize this Xiaohongshu post for me” — Reading/summarizing, not drafting an experience post.
- **N11** (negative, en): “What is Xiaohongshu / rednote?” — General knowledge question about the platform.

## Lint

| Level | Code | Finding |
|---|---|---|
| warning | `description-no-negative-scope` | Description states no negative scope ('Do not use when …'); near-miss prompts have nothing pushing them away. |
| warning | `description-language-gap` | Body contains 15 CJK characters but the description contains none. Prompts written in Chinese share no vocabulary with the trigger surface. |
| warning | `safety-auto-publish-command` | 3 match(es) for auto-publish-command: auto-publish — review context; a prohibition mentions the same words as an instruction. |

## Checklist coverage & with/without delta

_Static instruction coverage: does the skill body mention each checklist criterion? This is not a with/without-skill delta. Delta requires live runs; see the `delta` subcommand._

- Criteria instructed in skill body: **8/8**
- With/without delta: **not measured — no live model runs in this receipt**

| ID | Criterion | Instructed in body |
|---|---|---|
| C1 | Real test done, numbers recorded | ✅ |
| C2 | One takeaway a reader can copy/use | ✅ |
| C3 | Title ≤20 chars, number or outcome up front | ✅ |
| C4 | Diary voice, no AI-flavored lists or aphorisms | ✅ |
| C5 | No external links, no personal identifiers | ✅ |
| C6 | Cover original, scene-matched | ✅ |
| C7 | Topics real and relevant; auto-suggested activities joined | ✅ |
| C8 | Human reviewed, human publishes, rendered result verified | ✅ |

## Badge

`skill-ci 17/24 static · 3 warn`

```markdown
![skill-ci](badge.svg) <!-- replace with your hosted badge URL -->
```
