"""
coach_report.py
---------------
Generate coaching outputs from per-time-class selected games:
  - Annotated PGN   — one file, games grouped by format
  - HTML report     — tabbed by format (Bullet / Blitz / Rapid / Daily / All)
"""

import re
from datetime import datetime
from pathlib import Path

from analytics.coach_selector import (
    parse_pgn_headers,
    opening_family,
    get_my_accuracy,
    get_my_color,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def game_url(game: dict) -> str:
    source = game.get("source", "")
    gid = game.get("game_id", "")
    if source == "chess_com":
        return f"https://www.chess.com/game/live/{gid}"
    if source == "lichess":
        return f"https://lichess.org/{gid}"
    return ""


def result_symbol(result: str) -> str:
    return {"win": "1-0", "loss": "0-1", "draw": "1/2-1/2"}.get(result, "*")


def win_rate_pct(stats: dict) -> str:
    total = stats.get("win", 0) + stats.get("loss", 0) + stats.get("draw", 0)
    return f"{stats['win'] / total * 100:.0f}%" if total else "—"


def wld(stats: dict) -> str:
    return f"W{stats.get('win', 0)} L{stats.get('loss', 0)} D{stats.get('draw', 0)}"


def _resolve_opening(game: dict, headers: dict) -> str:
    return opening_family(
        headers.get("Opening") or headers.get("ECOUrl") or game.get("opening") or "Unknown"
    )


# ── PGN output ────────────────────────────────────────────────────────────────

def build_annotated_pgn(per_class: dict[str, list[dict]], username: str) -> str:
    """Return a single PGN with games grouped by time class."""
    all_parts: list[str] = []
    game_num = 0

    for tc, items in per_class.items():
        if not items:
            continue
        all_parts.append(f"; ══════ {tc.upper()} ══════")
        for item in items:
            game_num += 1
            game = item["game"]
            reasons = item["reasons"]
            pgn = game.get("pgn", "")
            headers = parse_pgn_headers(pgn)
            url = game_url(game)
            result_sym = result_symbol(game.get("result", "draw"))
            event_label = f"Coaching Review #{game_num} [{tc}] — {reasons[0]}"

            if game["source"] == "chess_com" and pgn:
                patched = re.sub(r'\[Event "[^"]*"\]', f'[Event "{event_label}"]', pgn, count=1)
                if url:
                    patched = re.sub(r'\[Site "[^"]*"\]', f'[Site "{url}"]', patched, count=1)
                move_start = _find_move_start(patched)
                comment = _pgn_comment(game_num, tc, reasons, game)
                patched = patched[:move_start] + comment + patched[move_start:]
                all_parts.append(patched.strip())
            else:
                played_at = (game.get("played_at") or "")[:10].replace("-", ".") or "????.??.??"
                hdr = "\n".join([
                    f'[Event "{event_label}"]',
                    f'[Site "{url}"]',
                    f'[Date "{played_at}"]',
                    '[White "?"]',
                    '[Black "?"]',
                    f'[Result "{result_sym}"]',
                ])
                opening = game.get("opening") or ""
                if opening:
                    hdr += f'\n[Opening "{opening}"]'
                tc_val = game.get("time_control") or game.get("time_class") or ""
                if tc_val:
                    hdr += f'\n[TimeControl "{tc_val}"]'
                comment = _pgn_comment(game_num, tc, reasons, game)
                moves = pgn.strip() if pgn else "*"
                if moves and not moves.endswith(result_sym):
                    moves = f"{moves} {result_sym}"
                all_parts.append(f"{hdr}\n\n{comment}{moves}")

    return "\n\n\n".join(all_parts)


def _find_move_start(pgn: str) -> int:
    last_bracket = pgn.rfind("]")
    if last_bracket == -1:
        return 0
    rest = pgn[last_bracket + 1:]
    stripped = rest.lstrip("\n\r ")
    return last_bracket + 1 + (len(rest) - len(stripped))


def _pgn_comment(idx: int, tc: str, reasons: list[str], game: dict) -> str:
    lines = [f"Game #{idx} ({tc}) selected for coaching."]
    for r in reasons:
        lines.append(f"  - {r}")
    headers = parse_pgn_headers(game.get("pgn", ""))
    acc = get_my_accuracy(game, headers)
    if acc is not None:
        lines.append(f"  Accuracy: {acc:.0f}%.")
    return "{ " + "  ".join(lines) + " }\n"


# ── HTML output ───────────────────────────────────────────────────────────────

_RESULT_BADGE = {
    "win":  ("WIN",  "#2d6a4f", "#d8f3dc"),
    "loss": ("LOSS", "#9d0208", "#ffcdd2"),
    "draw": ("DRAW", "#555",    "#e9ecef"),
}
_SOURCE_ICON = {"chess_com": "♟ Chess.com", "lichess": "🔱 Lichess"}
_TC_LABEL = {"bullet": "Bullet", "blitz": "Blitz", "rapid": "Rapid", "daily": "Daily"}


def build_html_report(
    all_games: list[dict],
    per_class_data: dict[str, dict],   # {tc: {"games": [...], "analysis": {...}, "selected": [...]}}
    username: str,
    last_n: int,
) -> str:
    now = datetime.utcnow().strftime("%Y-%m-%d")
    total = len(all_games)
    total_selected = sum(len(d["selected"]) for d in per_class_data.values())

    # Tab order: classes that have games, alphabetical but with a sensible order
    preferred = ["bullet", "blitz", "rapid", "daily"]
    tab_keys = [tc for tc in preferred if tc in per_class_data] + \
               [tc for tc in per_class_data if tc not in preferred]

    # ── Tab buttons
    tab_buttons = "".join(
        f'<button class="tab-btn" data-tab="{tc}" onclick="showTab(\'{tc}\')">'
        f'{_TC_LABEL.get(tc, tc.capitalize())} '
        f'<span class="tab-count">{len(per_class_data[tc]["games"])}</span></button>'
        for tc in tab_keys
    )

    # ── Per-tab content
    tab_panels = ""
    for tc in tab_keys:
        d = per_class_data[tc]
        analysis = d["analysis"]
        selected = d["selected"]
        games = d["games"]
        tab_panels += _build_tab_panel(tc, games, analysis, selected)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Coaching Review — {username} — {now}</title>
  <style>
    :root {{
      --bg:#f8f9fa; --card:#fff; --border:#dee2e6; --text:#212529;
      --sub:#6c757d; --accent:#1971c2; --good:#2f9e44; --bad:#c92a2a;
    }}
    @media (prefers-color-scheme:dark) {{
      :root {{--bg:#1a1a2e; --card:#16213e; --border:#2d3748; --text:#e2e8f0; --sub:#94a3b8;}}
    }}
    *{{box-sizing:border-box;margin:0;padding:0;}}
    body{{font-family:system-ui,sans-serif;background:var(--bg);color:var(--text);padding:2rem 1rem;}}
    .container{{max-width:900px;margin:0 auto;}}
    h1{{font-size:1.6rem;margin-bottom:.2rem;}}
    h2{{font-size:1.1rem;margin:1.75rem 0 .65rem;border-bottom:2px solid var(--border);padding-bottom:.35rem;}}
    h3{{font-size:.95rem;margin-bottom:.45rem;}}
    .sub-head{{color:var(--sub);font-size:.88rem;margin-bottom:1.5rem;}}

    /* Stat boxes */
    .stats-row{{display:flex;gap:.85rem;flex-wrap:wrap;margin-bottom:1.25rem;}}
    .stat-box{{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:.85rem 1.1rem;min-width:120px;text-align:center;}}
    .stat-num{{font-size:1.9rem;font-weight:700;color:var(--accent);}}
    .stat-lbl{{font-size:.74rem;color:var(--sub);margin-top:.2rem;line-height:1.4;}}

    /* Tabs */
    .tab-bar{{display:flex;gap:.5rem;flex-wrap:wrap;margin-bottom:1.25rem;border-bottom:2px solid var(--border);padding-bottom:.5rem;}}
    .tab-btn{{background:var(--card);border:2px solid var(--border);border-radius:6px 6px 0 0;
               padding:.45rem .9rem;cursor:pointer;font-size:.88rem;color:var(--sub);transition:all .15s;}}
    .tab-btn:hover{{border-color:var(--accent);color:var(--accent);}}
    .tab-btn.active{{border-color:var(--accent);background:var(--accent);color:#fff;font-weight:600;}}
    .tab-count{{font-size:.72rem;background:rgba(255,255,255,.25);border-radius:10px;padding:1px 5px;margin-left:3px;}}
    .tab-btn:not(.active) .tab-count{{background:var(--border);color:var(--sub);}}
    .tab-panel{{display:none;}}
    .tab-panel.active{{display:block;}}

    /* Color columns */
    .two-col{{display:flex;gap:.85rem;margin-bottom:1.25rem;}}
    .col-card{{flex:1;background:var(--card);border:1px solid var(--border);border-radius:8px;padding:.9rem;text-align:center;}}
    .big{{font-size:1.7rem;font-weight:700;color:var(--accent);}}
    .sub{{color:var(--sub);font-size:.82rem;}}

    /* Table */
    table{{width:100%;border-collapse:collapse;font-size:.86rem;}}
    th{{text-align:left;padding:.4rem .55rem;border-bottom:2px solid var(--border);color:var(--sub);font-weight:600;}}
    td{{padding:.38rem .55rem;border-bottom:1px solid var(--border);vertical-align:middle;}}
    tr:last-child td{{border-bottom:none;}}
    td.num{{text-align:right;}}
    .bar-wrap{{display:inline-block;width:55px;height:5px;background:var(--border);border-radius:3px;vertical-align:middle;margin-right:4px;}}
    .bar{{height:5px;background:var(--accent);border-radius:3px;}}

    /* Badges */
    .badge{{font-size:.68rem;font-weight:700;padding:1px 5px;border-radius:4px;margin-left:4px;}}
    .badge.bad{{background:#ffcdd2;color:var(--bad);}}
    .badge.good{{background:#d8f3dc;color:var(--good);}}
    .empty-msg{{color:var(--sub);font-size:.9rem;font-style:italic;padding:.5rem 0;}}

    /* Game cards */
    .game-card{{background:var(--card);border:1px solid var(--border);border-radius:8px;padding:.9rem 1.1rem;margin-bottom:.75rem;}}
    .game-card-header{{display:flex;align-items:center;flex-wrap:wrap;gap:.45rem;margin-bottom:.5rem;}}
    .game-num{{font-weight:700;font-size:.95rem;color:var(--accent);min-width:24px;}}
    .result-badge{{font-size:.68rem;font-weight:700;padding:2px 7px;border-radius:10px;}}
    .opening-name{{font-weight:600;font-size:.9rem;}}
    .acc-badge{{font-size:.72rem;background:#e7f5ff;color:#1971c2;padding:1px 7px;border-radius:10px;}}
    .tc-badge{{font-size:.68rem;background:var(--border);color:var(--sub);padding:1px 6px;border-radius:10px;}}
    .meta{{color:var(--sub);font-size:.74rem;margin-left:auto;}}
    .reason-list{{padding-left:1.2rem;}}
    .reason-list li{{font-size:.85rem;color:var(--sub);margin-bottom:.18rem;}}
    .game-link{{display:inline-block;margin-top:.4rem;font-size:.82rem;color:var(--accent);text-decoration:none;}}
    .game-link:hover{{text-decoration:underline;}}

    .footer{{margin-top:2.5rem;padding-top:.9rem;border-top:1px solid var(--border);color:var(--sub);font-size:.76rem;}}
  </style>
</head>
<body>
<div class="container">
  <h1>Coaching Review — {username}</h1>
  <p class="sub-head">Generated {now} · Last {last_n} games per format · {total_selected} selected</p>

  <div class="tab-bar" id="tabBar">
    {tab_buttons}
  </div>

  {tab_panels}

  <div class="footer">
    Games sourced from Chess.com and Lichess.
    Analysis based on win-rate patterns and Chess.com accuracy data where available.
  </div>
</div>

<script>
  function showTab(tc) {{
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tc));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + tc));
  }}
  // activate first tab on load
  const first = document.querySelector('.tab-btn');
  if (first) showTab(first.dataset.tab);
</script>
</body>
</html>"""

    return html


def _build_tab_panel(tc: str, games: list[dict], analysis: dict, selected: list[dict]) -> str:
    tc_label = _TC_LABEL.get(tc, tc.capitalize())
    n_selected = len(selected)
    total = len(games)
    wr = analysis["overall_win_rate"]
    avg_acc = analysis.get("avg_accuracy")

    acc_box = (
        f"<div class='stat-box'><div class='stat-num'>{avg_acc:.0f}%</div>"
        f"<div class='stat-lbl'>Avg accuracy<br>(Chess.com)</div></div>"
    ) if avg_acc is not None else ""

    stats_html = f"""
    <div class='stats-row'>
      <div class='stat-box'><div class='stat-num'>{total}</div><div class='stat-lbl'>{tc_label} games<br>(last {analysis.get('_last_n', 50)})</div></div>
      <div class='stat-box'><div class='stat-num'>{wr*100:.0f}%</div><div class='stat-lbl'>Win rate</div></div>
      {acc_box}
      <div class='stat-box'><div class='stat-num'>{n_selected}</div><div class='stat-lbl'>Selected for<br>coaching</div></div>
    </div>"""

    # Color breakdown
    c = analysis["color_stats"]
    color_html = f"""
    <div class='two-col'>
      <div class='col-card'><h3>As White</h3><p class='big'>{win_rate_pct(c['white'])}</p><p class='sub'>{wld(c['white'])}</p></div>
      <div class='col-card'><h3>As Black</h3><p class='big'>{win_rate_pct(c['black'])}</p><p class='sub'>{wld(c['black'])}</p></div>
    </div>"""

    # Opening table
    sorted_openings = sorted(analysis["opening_stats"].items(), key=lambda x: x[1]["total"], reverse=True)[:15]
    op_rows = ""
    for op, s in sorted_openings:
        badge = ""
        if op in analysis["problem_openings"]:
            badge = "<span class='badge bad'>⚠ Weakness</span>"
        elif op in analysis["strength_openings"]:
            badge = "<span class='badge good'>✓ Strength</span>"
        bar_w = int(s["win_rate"] * 100)
        op_rows += (
            f"<tr><td>{op}{badge}</td><td class='num'>{s['total']}</td>"
            f"<td class='num'>{s.get('win',0)}</td><td class='num'>{s.get('loss',0)}</td>"
            f"<td class='num'>{s.get('draw',0)}</td>"
            f"<td class='num'><div class='bar-wrap'><div class='bar' style='width:{bar_w}%'></div></div>"
            f"{win_rate_pct(s)}</td></tr>"
        )
    if not op_rows:
        op_rows = "<tr><td colspan='6' class='empty-msg'>No opening data available.</td></tr>"

    # Game cards
    game_cards = ""
    if not selected:
        game_cards = "<p class='empty-msg'>No games selected — not enough games in this format for the analysis window.</p>"
    for i, item in enumerate(selected, 1):
        game = item["game"]
        reasons = item["reasons"]
        url = game_url(game)
        result = game.get("result", "draw")
        badge_label, badge_fg, badge_bg = _RESULT_BADGE.get(result, ("?", "#555", "#eee"))
        headers = parse_pgn_headers(game.get("pgn", ""))
        op_name = _resolve_opening(game, headers)
        played_at = (game.get("played_at") or "")[:10]
        source_label = _SOURCE_ICON.get(game.get("source", ""), game.get("source", ""))
        my_r = game.get("my_rating")
        op_r = game.get("opponent_rating")
        rating_str = f"{my_r} vs {op_r}" if my_r and op_r else "ratings unknown"
        acc = get_my_accuracy(game, headers)
        acc_badge = f"<span class='acc-badge'>Acc {acc:.0f}%</span>" if acc is not None else ""
        reasons_html = "".join(f"<li>{r}</li>" for r in reasons)
        link_html = f'<a href="{url}" target="_blank" class="game-link">View game →</a>' if url else ""

        game_cards += f"""
        <div class='game-card'>
          <div class='game-card-header'>
            <span class='game-num'>#{i}</span>
            <span class='result-badge' style='color:{badge_fg};background:{badge_bg}'>{badge_label}</span>
            <span class='opening-name'>{op_name}</span>
            {acc_badge}
            <span class='meta'>{source_label} · {rating_str} · {played_at}</span>
          </div>
          <ul class='reason-list'>{reasons_html}</ul>
          {link_html}
        </div>"""

    return f"""
  <div class="tab-panel" id="tab-{tc}">
    <h2>{tc_label} — Overview</h2>
    {stats_html}
    {color_html}
    <h2>{tc_label} — Opening Performance</h2>
    <table>
      <tr><th>Opening</th><th>Games</th><th>W</th><th>L</th><th>D</th><th>Win %</th></tr>
      {op_rows}
    </table>
    <h2>{tc_label} — Selected Games ({n_selected})</h2>
    {game_cards}
  </div>"""


def _resolve_opening(game: dict, headers: dict) -> str:
    return opening_family(
        headers.get("Opening") or headers.get("ECOUrl") or game.get("opening") or "Unknown"
    )


# ── File writers ──────────────────────────────────────────────────────────────

def write_pgn(per_class: dict[str, list[dict]], username: str, output_path: Path) -> None:
    pgn = build_annotated_pgn(per_class, username)
    output_path.write_text(pgn, encoding="utf-8")


def write_html(
    all_games: list[dict],
    per_class_data: dict[str, dict],
    username: str,
    last_n: int,
    output_path: Path,
) -> None:
    html = build_html_report(all_games, per_class_data, username, last_n)
    output_path.write_text(html, encoding="utf-8")
