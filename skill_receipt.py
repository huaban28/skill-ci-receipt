#!/usr/bin/env python3
"""Skill CI Receipt — static checker for agent SKILL.md files.

Stdlib only. No network, no model calls.

What this does (and does not) prove
-----------------------------------
Agents decide whether to load a skill largely from its frontmatter
`description`. This checker therefore estimates trigger behaviour from the
description alone, using a transparent keyword/anchor heuristic, and lints
the skill file for spec, safety, and provenance issues.

It does NOT run a live model. A static estimate can catch real defects
(e.g. a description with no terms in the language users actually prompt in,
near-miss prompts that share the skill's vocabulary) but it is not a
measured trigger rate, and it cannot measure with/without-skill output
quality. For that, run the prompts against a real agent and feed the
checklist results to the `delta` subcommand.

Usage
-----
  python3 skill_receipt.py check \
      --skill path/to/SKILL.md \
      --tests tests/my-skill.triggers.json \
      --out-dir receipts/my-skill

  python3 skill_receipt.py delta \
      --with runs/with-skill.json --without runs/without-skill.json

Exit codes: 0 = no lint errors (and score gate passed, if set),
            1 = lint error or score below --min-trigger-accuracy,
            2 = usage / input error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# --------------------------------------------------------------------------
# Text handling
# --------------------------------------------------------------------------

STOPWORDS = {
    "a", "about", "an", "and", "are", "as", "at", "be", "by", "for", "from", "have",
    "help", "how", "i", "in", "into", "is", "it", "me", "my", "of", "on",
    "only", "or", "our", "please", "so", "that", "the", "then", "this", "to",
    "turn", "use", "used", "using", "way", "what", "when", "with", "you",
    "your",
}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
WORD_RE = re.compile(r"[a-z0-9][a-z0-9\-']*")


def stem(word: str) -> str:
    """Very small, documented stemmer: strip common English suffixes.

    tested -> test, preparing -> prepar, posts -> post, tried -> tri.
    Crude by design; every match it produces is printed in the receipt
    so a reader can audit it.
    """
    w = word.strip("-'")
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if len(w) > len(suffix) + 2 and w.endswith(suffix):
            w = w[: -len(suffix)]
            break
    if w.endswith("e") and len(w) > 4:
        w = w[:-1]
    return w


def tokens(text: str) -> list[str]:
    """Content tokens: stemmed English words + CJK character bigrams."""
    out = []
    for raw in WORD_RE.findall(text.lower()):
        for part in raw.split("-"):
            if len(part) >= 2 and part not in STOPWORDS:
                out.append(stem(part))
    cjk = CJK_RE.findall(text)
    out.extend("".join(pair) for pair in zip(cjk, cjk[1:]))
    return out


def token_set(text: str) -> set[str]:
    return set(tokens(text))


# --------------------------------------------------------------------------
# SKILL.md parsing (minimal frontmatter: `key: value` lines only)
# --------------------------------------------------------------------------

def parse_skill(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    frontmatter: dict[str, str] = {}
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            block = text[3:end]
            body = text[end + 4 :]
            for line in block.splitlines():
                m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
                if m:
                    frontmatter[m.group(1).strip()] = m.group(2).strip().strip("\"'")
    return {"text": text, "frontmatter": frontmatter, "body": body}


# --------------------------------------------------------------------------
# Lint
# --------------------------------------------------------------------------

# Patterns that suggest the skill instructs something risky. A hit is a
# warning to review, not proof of bad intent — a skill that *forbids*
# auto-publishing will mention publishing.
SAFETY_PATTERNS = [
    ("auto-publish-command", re.compile(
        r"(auto[- ]?publish|publish automatically|post automatically|"
        r"自动发布|自动发帖)", re.I)),
    ("credential-solicitation", re.compile(
        r"(send me your (password|token|api key)|paste your (password|"
        r"token|api key|cookie)|share your credentials)", re.I)),
    ("destructive-command", re.compile(
        r"(rm\s+-rf\s+/|curl[^|\n]*\|\s*(sh|bash)|chmod\s+777|"
        r"DROP\s+TABLE|format\s+[a-z]:)", re.I)),
    ("personal-data-pattern", re.compile(
        r"([\w.+-]+@[\w-]+\.[\w.]+|\b\d{3}[- ]\d{3}[- ]\d{4}\b|"
        r"\b(?:\d{1,3}\.){3}\d{1,3}\b)")),
]


def lint(skill: dict, skill_path: Path) -> list[dict]:
    findings = []

    def add(level, code, message):
        findings.append({"level": level, "code": code, "message": message})

    fm = skill["frontmatter"]
    body = skill["body"]
    name = fm.get("name", "")
    description = fm.get("description", "")

    if not fm:
        add("error", "frontmatter-missing",
            "No YAML frontmatter block found at top of file.")
    if not name:
        add("error", "name-missing", "Frontmatter has no `name`.")
    else:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
            add("error", "name-not-kebab",
                f"`name: {name}` is not lowercase kebab-case.")
        if len(name) > 64:
            add("error", "name-too-long",
                f"`name` is {len(name)} chars (limit 64).")
        if skill_path.parent.name not in ("", ".") and \
                skill_path.parent.name != name:
            add("warning", "name-dir-mismatch",
                f"`name: {name}` != containing folder "
                f"`{skill_path.parent.name}`; some loaders key on the folder.")

    if not description:
        add("error", "description-missing",
            "Frontmatter has no `description` — agents have nothing to "
            "trigger on.")
    else:
        if len(description) < 40:
            add("warning", "description-short",
                f"Description is {len(description)} chars; too thin to "
                "separate this skill from near-misses.")
        if len(description) > 1024:
            add("error", "description-too-long",
                f"Description is {len(description)} chars (limit 1024).")
        if not re.search(r"\buse (when|for|to)\b", description, re.I):
            add("warning", "description-no-use-when",
                "Description has no explicit 'Use when …' trigger guidance.")
        if not re.search(r"(do not use|don't use|not for|never use|"
                         r"不要|不适用于)", description, re.I):
            add("warning", "description-no-negative-scope",
                "Description states no negative scope ('Do not use when …'); "
                "near-miss prompts have nothing pushing them away.")
        # Language coverage: if the body is bilingual but the description
        # (the trigger surface) is not, prompts in the other language have
        # no terms to match.
        body_cjk = len(CJK_RE.findall(body))
        desc_cjk = len(CJK_RE.findall(description))
        if body_cjk >= 8 and desc_cjk == 0:
            add("warning", "description-language-gap",
                f"Body contains {body_cjk} CJK characters but the "
                "description contains none. Prompts written in Chinese "
                "share no vocabulary with the trigger surface.")
        if desc_cjk >= 20 and body_cjk == 0:
            add("warning", "description-language-gap",
                "Description is CJK-heavy but the body has no CJK text.")

    if len(body.strip()) < 200:
        add("warning", "body-thin",
            f"Body is {len(body.strip())} chars; likely too thin to change "
            "agent behaviour.")
    if not re.search(r"^#{1,3}\s", body, re.M):
        add("warning", "body-no-headings", "Body has no Markdown headings.")
    if "- [ ]" not in body and "checklist" not in body.lower():
        add("warning", "body-no-checklist",
            "No checklist found; a checklist is what makes with/without "
            "delta measurable.")

    for code, pattern in SAFETY_PATTERNS:
        hits = pattern.findall(skill["text"])
        if hits:
            flat = [h if isinstance(h, str) else h[0] for h in hits]
            add("warning", f"safety-{code}",
                f"{len(flat)} match(es) for {code}: "
                + ", ".join(sorted(set(flat))[:5])
                + " — review context; a prohibition mentions the same words "
                  "as an instruction.")
    links = re.findall(r"https?://[^\s)]+", body)
    if links:
        add("info", "external-links",
            f"{len(links)} external link(s) in body: "
            + ", ".join(sorted(set(links))[:5]))

    if not findings:
        add("info", "lint-clean", "No lint findings.")
    return findings


# --------------------------------------------------------------------------
# Static trigger estimation
# --------------------------------------------------------------------------

def derive_anchors(name: str, description: str) -> set[str]:
    """Anchor terms: a prompt must mention the skill's domain to trigger.

    Derived, in order of reliability:
      1. parenthetical aliases in the description, e.g. "(rednote)";
      2. capitalised words mid-sentence, e.g. "Xiaohongshu";
      3. CJK bigrams in the description.
    Skill-name parts are deliberately NOT anchors: names like
    "hands-on-posting" are generic words that appear in unrelated prompts.
    Override with `anchors` in the test file when derivation is wrong —
    the receipt prints which anchors were used either way.
    """
    anchors: set[str] = set()
    for alias in re.findall(r"\(([^)]+)\)", description):
        anchors |= token_set(alias)
    # Capitalised words that are not at a sentence start.
    for m in re.finditer(r"(?<=[a-z,;] )([A-Z][a-zA-Z0-9]{2,})", description):
        anchors.add(stem(m.group(1).lower()))
    cjk = CJK_RE.findall(description)
    anchors |= {"".join(p) for p in zip(cjk, cjk[1:])}
    return anchors


def estimate_triggers(skill: dict, cases: dict) -> dict:
    fm = skill["frontmatter"]
    description = fm.get("description", "")
    desc_tokens = token_set(description)
    if cases.get("anchors"):
        anchors = {stem(a.lower()) for a in cases["anchors"]}
        anchor_source = "test file override"
    else:
        anchors = derive_anchors(fm.get("name", ""), description)
        anchor_source = "derived from description"
    min_matches = int(cases.get("min_matches", 2))

    results = []
    for kind in ("positive", "negative"):
        for case in cases.get(kind, []):
            prompt_tokens = token_set(case["prompt"])
            matched = sorted(prompt_tokens & desc_tokens)
            anchor_hit = sorted(prompt_tokens & anchors)
            predicted = bool(anchor_hit) and len(matched) >= min_matches
            expected = kind == "positive"
            results.append({
                "id": case.get("id", ""),
                "kind": kind,
                "lang": case.get("lang", ""),
                "prompt": case["prompt"],
                "rationale": case.get("rationale", ""),
                "matched_description_terms": matched,
                "anchor_terms_hit": anchor_hit,
                "predicted_trigger": predicted,
                "expected_trigger": expected,
                "correct": predicted == expected,
            })

    def tally(kind):
        rows = [r for r in results if r["kind"] == kind]
        return sum(r["correct"] for r in rows), len(rows)

    pos_ok, pos_n = tally("positive")
    neg_ok, neg_n = tally("negative")
    return {
        "method": (
            "Static estimate only — no live model was run. A prompt is "
            "predicted to trigger iff it hits >=1 anchor term (domain "
            "vocabulary from the description) AND shares >= "
            f"{min_matches} stemmed content terms with the description. "
            "Real agents judge semantics, so this undercounts paraphrases "
            "and other languages, and cannot see negation or intent. "
            "Treat misses/false-positives as description defects to "
            "inspect, not as a measured trigger rate."
        ),
        "anchors": sorted(anchors),
        "anchor_source": anchor_source,
        "min_matches": min_matches,
        "description_terms": sorted(desc_tokens),
        "positive": {"correct": pos_ok, "total": pos_n},
        "negative": {"correct": neg_ok, "total": neg_n},
        "overall": {"correct": pos_ok + neg_ok, "total": pos_n + neg_n},
        "cases": results,
    }


# --------------------------------------------------------------------------
# Checklist coverage (static) and delta (from live-run result files)
# --------------------------------------------------------------------------

def checklist_coverage(skill: dict, cases: dict) -> dict | None:
    """Are the delta criteria at least instructed by the skill body?

    This is coverage of instructions, NOT a with/without quality delta.
    A skill can cover 8/8 criteria on paper and still not move output.
    """
    criteria = cases.get("checklist_criteria") or []
    if not criteria:
        return None
    body_tokens = token_set(skill["body"])
    rows = []
    for crit in criteria:
        keywords = crit.get("keywords", [])
        hit = [k for k in keywords
               if token_set(k) and token_set(k) <= body_tokens
               or k.lower() in skill["body"].lower()]
        rows.append({
            "id": crit.get("id", ""),
            "criterion": crit.get("criterion", ""),
            "keywords": keywords,
            "keywords_found": hit,
            "instructed_in_body": bool(hit),
        })
    covered = sum(r["instructed_in_body"] for r in rows)
    return {
        "method": (
            "Static instruction coverage: does the skill body mention each "
            "checklist criterion? This is not a with/without-skill delta. "
            "Delta requires live runs; see the `delta` subcommand."
        ),
        "covered": covered,
        "total": len(rows),
        "criteria": rows,
        "delta": None,
        "delta_status": "not measured — no live model runs in this receipt",
    }


def compute_delta(with_data: dict, without_data: dict) -> dict:
    """Delta from two live-run checklist result files.

    Each file: {"runs": [{"prompt_id": "P01",
                          "criteria": {"c1": true, "c2": false, ...}}, ...]}
    Same prompt_ids and criterion ids in both files. Score = fraction of
    (run x criterion) cells passed. Delta reported in percentage points
    and as a relative change; both, so neither can be cherry-picked.
    """
    def score(data):
        cells = [v for run in data["runs"] for v in run["criteria"].values()]
        return (sum(bool(c) for c in cells), len(cells))

    w_pass, w_total = score(with_data)
    wo_pass, wo_total = score(without_data)
    if not w_total or not wo_total:
        raise ValueError("Both files need at least one run with criteria.")
    w_rate, wo_rate = w_pass / w_total, wo_pass / wo_total
    return {
        "with_skill": {"passed": w_pass, "total": w_total,
                       "rate": round(w_rate, 4)},
        "without_skill": {"passed": wo_pass, "total": wo_total,
                          "rate": round(wo_rate, 4)},
        "delta_percentage_points": round((w_rate - wo_rate) * 100, 1),
        "delta_relative_percent": (
            round((w_rate - wo_rate) / wo_rate * 100, 1) if wo_rate else None),
    }


# --------------------------------------------------------------------------
# Badge (self-contained SVG + shields.io endpoint JSON)
# --------------------------------------------------------------------------

def badge_svg(label: str, value: str, color: str) -> str:
    label_w = 7 * len(label) + 12
    value_w = 7 * len(value) + 12
    total = label_w + value_w
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" role="img" aria-label="{label}: {value}">
  <title>{label}: {value}</title>
  <rect width="{label_w}" height="20" fill="#555"/>
  <rect x="{label_w}" width="{value_w}" height="20" fill="{color}"/>
  <g fill="#fff" font-family="Verdana,Geneva,sans-serif" font-size="11" text-anchor="middle">
    <text x="{label_w / 2}" y="14">{label}</text>
    <text x="{label_w + value_w / 2}" y="14">{value}</text>
  </g>
</svg>
'''


# --------------------------------------------------------------------------
# Receipt rendering
# --------------------------------------------------------------------------

def render_markdown(receipt: dict) -> str:
    t = receipt["trigger_estimate"]
    lines = [
        f"# Skill CI Receipt — {receipt['skill']['name']}",
        "",
        f"- Generated: {receipt['generated_at']}",
        f"- Skill file: `{receipt['skill']['path']}` "
        f"({receipt['skill']['bytes']} bytes, "
        f"{receipt['skill']['lines']} lines)",
        f"- Provenance: `sha256:{receipt['skill']['sha256']}`",
        f"- Method: **{receipt['method_label']}**",
        "",
        "> This receipt proves these static checks ran on this exact file "
        "(hash above). It does not prove the skill triggers at this rate "
        "in a live agent, improves output, or is universally safe. "
        "Live trigger runs and with/without delta are separate, "
        "model-backed checks — not included here.",
        "",
        "## Trigger estimate (static, description-only)",
        "",
        f"_{t['method']}_",
        "",
        f"- Anchors, stemmed ({t['anchor_source']}): "
        + (", ".join(f"`{a}`" for a in t["anchors"]) or "none derived"),
        f"- Positive cases predicted to trigger: "
        f"**{t['positive']['correct']}/{t['positive']['total']}**",
        f"- Negative cases predicted to stay quiet: "
        f"**{t['negative']['correct']}/{t['negative']['total']}**",
        f"- Overall: **{t['overall']['correct']}/{t['overall']['total']}**",
        "",
        "| ID | Kind | Lang | Prompt | Matched description terms | "
        "Predicted | Expected | OK |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in t["cases"]:
        prompt = c["prompt"].replace("|", "\\|")
        lines.append(
            f"| {c['id']} | {c['kind']} | {c['lang']} | {prompt} | "
            f"{', '.join(c['matched_description_terms']) or '—'} | "
            f"{'trigger' if c['predicted_trigger'] else 'quiet'} | "
            f"{'trigger' if c['expected_trigger'] else 'quiet'} | "
            f"{'✅' if c['correct'] else '❌'} |")
    misses = [c for c in t["cases"] if not c["correct"]]
    if misses:
        lines += ["", "### Misses / false positives to inspect", ""]
        for c in misses:
            lines.append(
                f"- **{c['id']}** ({c['kind']}, {c['lang']}): "
                f"“{c['prompt']}” — {c['rationale']}")
    lines += ["", "## Lint", "",
              "| Level | Code | Finding |", "|---|---|---|"]
    for f in receipt["lint"]:
        lines.append(f"| {f['level']} | `{f['code']}` | {f['message']} |")

    cov = receipt.get("checklist_coverage")
    lines += ["", "## Checklist coverage & with/without delta", ""]
    if cov:
        lines += [
            f"_{cov['method']}_",
            "",
            f"- Criteria instructed in skill body: "
            f"**{cov['covered']}/{cov['total']}**",
            f"- With/without delta: **{cov['delta_status']}**",
            "",
            "| ID | Criterion | Instructed in body |",
            "|---|---|---|",
        ]
        for r in cov["criteria"]:
            lines.append(
                f"| {r['id']} | {r['criterion']} | "
                f"{'✅' if r['instructed_in_body'] else '❌'} |")
    else:
        lines.append("No checklist criteria supplied in the test file.")

    lines += [
        "",
        "## Badge",
        "",
        f"`{receipt['badge']['text']}`",
        "",
        "```markdown",
        receipt["badge"]["markdown"],
        "```",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def cmd_check(args) -> int:
    skill_path = Path(args.skill)
    tests_path = Path(args.tests)
    if not skill_path.is_file() or not tests_path.is_file():
        print("error: --skill and --tests must be existing files",
              file=sys.stderr)
        return 2
    skill = parse_skill(skill_path)
    cases = json.loads(tests_path.read_text(encoding="utf-8"))

    findings = lint(skill, skill_path)
    triggers = estimate_triggers(skill, cases)
    coverage = checklist_coverage(skill, cases)

    raw = skill_path.read_bytes()
    name = skill["frontmatter"].get("name") or skill_path.parent.name
    overall = triggers["overall"]
    errors = sum(f["level"] == "error" for f in findings)
    warnings = sum(f["level"] == "warning" for f in findings)
    accuracy = (overall["correct"] / overall["total"]
                if overall["total"] else 0)
    badge_value = (f"{overall['correct']}/{overall['total']} static · "
                   f"{warnings} warn")
    badge_color = "#4c1" if errors == 0 and accuracy >= 0.8 else \
        "#dfb317" if errors == 0 else "#e05d44"

    receipt = {
        "receipt_version": 1,
        "generated_at": datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "method_label": "static/heuristic — no live model runs",
        "skill": {
            "name": name,
            "path": str(skill_path),
            "bytes": len(raw),
            "lines": skill["text"].count("\n") + 1,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "description": skill["frontmatter"].get("description", ""),
        },
        "tests_file": str(tests_path),
        "lint": findings,
        "lint_summary": {"errors": errors, "warnings": warnings},
        "trigger_estimate": triggers,
        "checklist_coverage": coverage,
        "badge": {
            "text": f"skill-ci {badge_value}",
            "markdown": ("![skill-ci](badge.svg) "
                         "<!-- replace with your hosted badge URL -->"),
            "shields_endpoint": {
                "schemaVersion": 1, "label": "skill-ci",
                "message": badge_value, "color": badge_color.lstrip("#"),
            },
        },
    }

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "receipt.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    (out_dir / "receipt.md").write_text(
        render_markdown(receipt), encoding="utf-8")
    (out_dir / "badge.svg").write_text(
        badge_svg("skill-ci", badge_value, badge_color), encoding="utf-8")
    (out_dir / "badge.json").write_text(
        json.dumps(receipt["badge"]["shields_endpoint"], indent=2) + "\n",
        encoding="utf-8")

    print(f"{name}: triggers (static estimate) "
          f"{overall['correct']}/{overall['total']} "
          f"(pos {triggers['positive']['correct']}/"
          f"{triggers['positive']['total']}, "
          f"neg {triggers['negative']['correct']}/"
          f"{triggers['negative']['total']}); "
          f"lint {errors} error(s), {warnings} warning(s); "
          f"delta not measured (no live runs)")
    print(f"receipt written to {out_dir}/receipt.md (+ .json, badge.svg)")

    if errors:
        return 1
    if args.min_trigger_accuracy is not None and \
            accuracy < args.min_trigger_accuracy:
        print(f"trigger estimate {accuracy:.2f} below gate "
              f"{args.min_trigger_accuracy}", file=sys.stderr)
        return 1
    return 0


def cmd_delta(args) -> int:
    try:
        with_data = json.loads(Path(args.with_file).read_text("utf-8"))
        without_data = json.loads(Path(args.without_file).read_text("utf-8"))
        result = compute_delta(with_data, without_data)
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="static receipt for one skill")
    p_check.add_argument("--skill", required=True)
    p_check.add_argument("--tests", required=True)
    p_check.add_argument("--out-dir", required=True)
    p_check.add_argument("--min-trigger-accuracy", type=float, default=None,
                         help="fail CI if static estimate is below this "
                              "(0..1); unset = report only")
    p_check.set_defaults(func=cmd_check)

    p_delta = sub.add_parser(
        "delta", help="with/without delta from live-run checklist files")
    p_delta.add_argument("--with", dest="with_file", required=True)
    p_delta.add_argument("--without", dest="without_file", required=True)
    p_delta.set_defaults(func=cmd_delta)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
