"""
Demo UI — builds a single static HTML page from the files in outputs/.

Shows, in three tabs:
  1. Réponses  — session 1 and session 2 answers side by side
  2. Mémoire   — what the agent changed in its memory store between sessions
  3. Autres    — any other outputs/*.txt file (extra sessions from stretch goals)

It makes NO API call: it only reads files, so it is safe to use live.

Inputs (all in outputs/):
    session1.txt, session2.txt          written by run_session_1/2.py
    memory_after_session1.txt           python inspect_memory.py --full > outputs/memory_after_session1.txt
    memory_after_session2.txt           python inspect_memory.py --full > outputs/memory_after_session2.txt

Usage:
    python build_demo_ui.py             # writes outputs/demo.html
    python build_demo_ui.py --serve     # also serves it on http://localhost:8000/demo.html
"""

import difflib
import html
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import markdown
except ImportError:
    raise SystemExit("Missing dependency. Run:  pip install -r requirements.txt")


OUTPUT_DIR = Path("outputs")
PAGE = OUTPUT_DIR / "demo.html"
PORT = 8000

MEMORY_HEADER = re.compile(r"^--- (/\S+)  \(\d+ chars\) ---$")
KNOWN = {
    "session1.txt",
    "session2.txt",
    "memory_after_session1.txt",
    "memory_after_session2.txt",
}


def render_markdown(text: str) -> str:
    # Agent messages are concatenated without separators, so a horizontal
    # rule can end up glued to the previous sentence ("...answer you.---").
    text = re.sub(r"(?<=[^\s-])---\n", "\n\n---\n", text)
    # python-markdown is stricter than the agent's Markdown: nested list items
    # need a 4-space indent, and a list needs a blank line before it.
    item = r"(?:[-*+]|\d+\.) "
    text = re.sub(rf"^ {{2,3}}(?={item})", "    ", text, flags=re.MULTILINE)
    text = re.sub(rf"^(?!\s*{item})(\S.*)\n(?=\s*{item})", r"\1\n\n", text, flags=re.MULTILINE)
    rendered = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    return re.sub(r"~~(.+?)~~", r"<del>\1</del>", rendered)


def parse_session(path: Path) -> dict | None:
    """Split a session output file into its question and answer."""
    if not path.exists():
        return None
    raw = path.read_text()
    question = re.search(r"^Question: (.*)$", raw, re.MULTILINE)
    _, _, answer = raw.partition("--- ANSWER ---\n")
    return {
        "question": question.group(1) if question else "",
        "answer": answer.strip() or raw.strip(),
    }


def parse_memory(path: Path) -> dict[str, str] | None:
    """Parse the output of `inspect_memory.py --full` into {memory path: content}."""
    if not path.exists():
        return None
    memories: dict[str, list[str]] = {}
    current = None
    for line in path.read_text().splitlines():
        header = MEMORY_HEADER.match(line)
        if header:
            current = header.group(1)
            memories[current] = []
        elif current is not None:
            memories[current].append(line)
    return {name: "\n".join(lines).strip() for name, lines in memories.items()}


def diff_lines(before: str, after: str) -> tuple[str, int, int]:
    """Full text of `after` with removed lines kept in place. Returns (html, added, removed)."""
    a, b = before.splitlines(), after.splitlines()
    rows, added, removed = [], 0, 0
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            removed += a2 - a1
            rows += [f'<div class="line del">- {html.escape(l) or "&nbsp;"}</div>' for l in a[a1:a2]]
        if tag in ("replace", "insert"):
            added += b2 - b1
            rows += [f'<div class="line add">+ {html.escape(l) or "&nbsp;"}</div>' for l in b[b1:b2]]
        if tag == "equal":
            rows += [f'<div class="line">  {html.escape(l) or "&nbsp;"}</div>' for l in b[b1:b2]]
    return "\n".join(rows), added, removed


def memory_section(before: dict[str, str] | None, after: dict[str, str] | None) -> str:
    if before is None or after is None:
        return (
            '<p class="empty">Instantanés de mémoire absents. Après chaque session, lancez '
            "<code>python inspect_memory.py --full &gt; outputs/memory_after_sessionN.txt</code>.</p>"
        )
    cards = []
    counts = {"Ajouté": 0, "Modifié": 0, "Supprimé": 0, "Inchangé": 0}
    for name in sorted(set(before) | set(after)):
        old, new = before.get(name, ""), after.get(name, "")
        if name not in before:
            status, css = "Ajouté", "added"
        elif name not in after:
            status, css = "Supprimé", "removed"
        elif old != new:
            status, css = "Modifié", "changed"
        else:
            status, css = "Inchangé", "same"
        counts[status] += 1
        body, added, removed = diff_lines(old, new)
        stats = f'<span class="stat add">+{added}</span> <span class="stat del">−{removed}</span>'
        cards.append(
            f'<details class="memory" {"open" if css != "same" else ""}>'
            f'<summary><span class="badge {css}">{status}</span> <code>{html.escape(name)}</code> {stats}</summary>'
            f'<div class="diff">{body}</div></details>'
        )
    summary = " · ".join(f"{n} {label.lower()}{'s' if n > 1 else ''}" for label, n in counts.items() if n)
    return (
        f'<p class="summary">Fichiers en mémoire : {len(before)} après la session 1, {len(after)} après la session 2 — {summary}.</p>'
        '<p class="legend"><span class="stat add">+ ligne écrite en session 2</span> '
        '<span class="stat del">− ligne de la session 1 remplacée</span></p>' + "\n".join(cards)
    )


def answers_section(s1: dict | None, s2: dict | None) -> str:
    def column(title: str, subtitle: str, session: dict | None, script: str) -> str:
        if session is None:
            body = f'<p class="empty">Pas encore de sortie. Lancez <code>python {script}</code>.</p>'
        else:
            body = render_markdown(session["answer"])
        return (
            f'<section class="answer"><header><h2>{title}</h2><p>{subtitle}</p></header>'
            f'<div class="markdown">{body}</div></section>'
        )

    return (
        '<div class="columns">'
        + column("Session 1", "Documents de janvier, mémoire vide", s1, "run_session_1.py")
        + column("Session 2", "Mise à jour de mai, mémoire de la session 1", s2, "run_session_2.py")
        + "</div>"
    )


def extras_section(paths: list[Path]) -> str:
    blocks = []
    for path in paths:
        session = parse_session(path)
        question = f'<p class="extra-question">{html.escape(session["question"])}</p>' if session["question"] else ""
        blocks.append(
            f'<section class="answer"><header><h2>{html.escape(path.name)}</h2></header>'
            f'{question}<div class="markdown">{render_markdown(session["answer"])}</div></section>'
        )
    return "\n".join(blocks)


CSS = """
:root { --bg:#f6f7f9; --card:#fff; --text:#1c2230; --muted:#5d6678; --line:#dfe3ea; --accent:#3257d6;
        --add-bg:#e3f6e8; --add:#136b2d; --del-bg:#fde7e7; --del:#a11d1d; --code:#eef0f4; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#12151b; --card:#1b1f28; --text:#e7eaf0; --muted:#9aa3b5; --line:#2c3340; --accent:#8fa6ff;
          --add-bg:#12351f; --add:#7fe0a0; --del-bg:#421c1c; --del:#ff9c9c; --code:#262c38; }
}
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:17px/1.55 system-ui, "Segoe UI", sans-serif; }
.top { position:sticky; top:0; z-index:2; background:var(--card); border-bottom:1px solid var(--line); padding:14px 28px 0; }
.top h1 { margin:0; font-size:15px; font-weight:600; color:var(--muted); letter-spacing:.04em; text-transform:uppercase; }
.question { margin:6px 0 12px; font-size:21px; font-weight:600; max-width:60em; }
nav { display:flex; gap:4px; }
nav button { font:inherit; font-weight:600; color:var(--muted); background:none; border:0; border-bottom:3px solid transparent;
             padding:8px 16px; cursor:pointer; }
nav button.active { color:var(--accent); border-bottom-color:var(--accent); }
main { padding:24px 28px 60px; }
.tab { display:none; } .tab.active { display:block; }
.columns { display:grid; grid-template-columns:1fr 1fr; gap:20px; align-items:start; }
@media (max-width: 900px) { .columns { grid-template-columns:1fr; } }
.answer { background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; margin-bottom:20px; }
.answer header { padding:14px 20px; border-bottom:1px solid var(--line); }
.answer h2 { margin:0; font-size:19px; } .answer header p { margin:2px 0 0; color:var(--muted); font-size:14px; }
.markdown { padding:4px 20px 16px; overflow-wrap:anywhere; }
.markdown h1, .markdown h2, .markdown h3 { font-size:18px; margin:20px 0 6px; }
.markdown table { border-collapse:collapse; width:100%; font-size:15px; margin:10px 0; }
.markdown th, .markdown td { border:1px solid var(--line); padding:6px 9px; text-align:left; vertical-align:top; }
.markdown code, summary code, .empty code { background:var(--code); padding:1px 5px; border-radius:4px; font-size:.9em; }
.markdown hr { border:0; border-top:1px solid var(--line); margin:16px 0; }
.markdown blockquote { margin:10px 0; padding:2px 14px; border-left:3px solid var(--line); color:var(--muted); }
.markdown del { color:var(--del); }
.summary { font-size:19px; font-weight:600; margin:0 0 4px; } .legend { margin:0 0 18px; font-size:14px; }
.memory { background:var(--card); border:1px solid var(--line); border-radius:10px; margin-bottom:14px; overflow:hidden; }
.memory summary { padding:12px 18px; cursor:pointer; font-weight:600; }
.badge { display:inline-block; font-size:13px; padding:2px 9px; border-radius:99px; margin-right:6px; background:var(--code); color:var(--muted); }
.badge.added { background:var(--add-bg); color:var(--add); } .badge.removed { background:var(--del-bg); color:var(--del); }
.badge.changed { background:var(--accent); color:var(--card); }
.stat { font-size:13px; font-weight:600; padding:1px 6px; border-radius:4px; }
.stat.add, .line.add { background:var(--add-bg); color:var(--add); } .stat.del, .line.del { background:var(--del-bg); color:var(--del); }
.diff { border-top:1px solid var(--line); padding:10px 0; font:14px/1.5 ui-monospace, Consolas, monospace; overflow-x:auto; }
.line { white-space:pre-wrap; padding:0 18px; overflow-wrap:anywhere; }
.extra-question { margin:0; padding:12px 20px; border-bottom:1px solid var(--line); font-weight:600; }
.empty { color:var(--muted); padding:16px 0; }
"""

JS = """
document.querySelectorAll('nav button').forEach(button => button.addEventListener('click', () => {
  document.querySelectorAll('nav button, .tab').forEach(el => el.classList.remove('active'));
  button.classList.add('active');
  document.getElementById(button.dataset.tab).classList.add('active');
  window.scrollTo(0, 0);
}));
"""


def build() -> Path:
    if not OUTPUT_DIR.exists():
        raise SystemExit("No outputs/ folder yet. Run run_session_1.py first.")

    s1 = parse_session(OUTPUT_DIR / "session1.txt")
    s2 = parse_session(OUTPUT_DIR / "session2.txt")
    extras = sorted(p for p in OUTPUT_DIR.glob("*.txt") if p.name not in KNOWN)
    question = (s1 or s2 or {}).get("question", "")

    tabs = [
        ("answers", "Réponses", answers_section(s1, s2)),
        (
            "memory",
            "Mémoire",
            memory_section(
                parse_memory(OUTPUT_DIR / "memory_after_session1.txt"),
                parse_memory(OUTPUT_DIR / "memory_after_session2.txt"),
            ),
        ),
    ]
    if extras:
        tabs.append(("extras", "Autres sessions", extras_section(extras)))

    buttons = "".join(
        f'<button data-tab="{tab_id}" class="{"active" if i == 0 else ""}">{label}</button>'
        for i, (tab_id, label, _) in enumerate(tabs)
    )
    panels = "".join(
        f'<div id="{tab_id}" class="tab {"active" if i == 0 else ""}">{content}</div>'
        for i, (tab_id, _, content) in enumerate(tabs)
    )

    PAGE.write_text(
        f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Institutional Memory Agent — démo</title>
<style>{CSS}</style>
</head>
<body>
<div class="top">
  <h1>Institutional Memory Agent — même question, deux sessions</h1>
  <p class="question">« {html.escape(question)} »</p>
  <nav>{buttons}</nav>
</div>
<main>{panels}</main>
<script>{JS}</script>
</body>
</html>
""",
        encoding="utf-8",
    )
    return PAGE


def main() -> None:
    page = build()
    print(f"Wrote {page}")
    if "--serve" in sys.argv:
        handler = partial(SimpleHTTPRequestHandler, directory=str(OUTPUT_DIR))
        print(f"Serving on http://localhost:{PORT}/{page.name}  (Ctrl+C to stop)")
        try:
            ThreadingHTTPServer(("127.0.0.1", PORT), handler).serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
