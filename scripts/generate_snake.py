#!/usr/bin/env python3
"""
Generate light and dark animated GitHub Contribution Snake SVGs.
- Solid, continuous blue snake body that moves at a smooth, balanced pace and grows as it eats
- Smooth, momentum-preserving pathfinding (straight runs, minimal turns) with varied routes per round
- Score reflects the actual GitHub contributions eaten (weighted by each square's contributionCount)
- Falls back to spawning red apples if the user has 0 (or very few) contributions
- Intentionally bonks into itself, slowly dissolves the full screen to pure black with a retro
  8-bit chromatic-aberration GAME OVER + score screen, then folds/flips shut before restarting
- Zero external dependencies (Python 3 standard library only)
"""

from collections import deque
import json
import os
import random
import sys
import urllib.request

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

THEMES = {
    "light": {
        "levels": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
        "body": "#2563eb",
        "head": "#1d4ed8",
        "head_highlight": "#60a5fa",
        "eye_white": "#ffffff",
        "eye_pupil": "#0f172a",
        "x_eye": "#ffffff",
        "tongue": "#ef4444",
        "spark": "#f59e0b",
        "apple": "#ef4444",
        "apple_leaf": "#22c55e",
        "crease": "#38bdf8",
    },
    "dark": {
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "body": "#38bdf8",
        "head": "#0ea5e9",
        "head_highlight": "#7dd3fc",
        "eye_white": "#f8fafc",
        "eye_pupil": "#0f172a",
        "x_eye": "#0f172a",
        "tongue": "#fb7185",
        "spark": "#facc15",
        "apple": "#f87171",
        "apple_leaf": "#4ade80",
        "crease": "#38bdf8",
    },
}

PIXEL_FONT = {
    "G": [
        ".####.",
        "##....",
        "##.###",
        "##..##",
        ".####.",
    ],
    "A": [
        ".####.",
        "##..##",
        "######",
        "##..##",
        "##..##",
    ],
    "M": [
        "##...##",
        "###.###",
        "#######",
        "##.#.##",
        "##...##",
    ],
    "E": [
        "######",
        "##....",
        "#####.",
        "##....",
        "######",
    ],
    "O": [
        ".####.",
        "##..##",
        "##..##",
        "##..##",
        ".####.",
    ],
    "V": [
        "##..##",
        "##..##",
        "##..##",
        ".####.",
        "..##..",
    ],
    "R": [
        "#####.",
        "##..##",
        "#####.",
        "##.##.",
        "##..##",
    ],
    " ": [
        "...",
        "...",
        "...",
        "...",
        "...",
    ],
}

PITCH = 14
CELL = 10
PAD_X = 16
PAD_Y = 16
NUM_ROUNDS = 2
MAX_LEN = 36
MAX_EAT_STEPS = 145


def fetch_contributions(username: str, token: str):
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks {
              contributionDays {
                weekday
                contributionLevel
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "contribution-snake-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    width = len(weeks)
    height = 7
    grid = [[0 for _ in range(width)] for _ in range(height)]
    counts = [[0 for _ in range(width)] for _ in range(height)]

    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            y = int(day["weekday"])
            grid[y][x] = LEVEL_MAP.get(day["contributionLevel"], 0)
            counts[y][x] = int(day.get("contributionCount", 0))

    return grid, counts


def ordered_dirs(heading, prefer_vertical=False):
    """Order directions to preserve straight-line momentum and avoid zigzagging."""
    hx, hy = heading
    base = [(0, 1), (0, -1), (1, 0), (-1, 0)] if prefer_vertical else [(1, 0), (-1, 0), (0, 1), (0, -1)]
    if (hx, hy) in base:
        base.remove((hx, hy))
        return [(hx, hy)] + base
    return base


def neighbors(pos, width, height, heading=(1, 0), prefer_vertical=False):
    x, y = pos
    for dx, dy in ordered_dirs(heading, prefer_vertical):
        nx, ny = x + dx, y + dy
        if 0 <= nx < width and 0 <= ny < height:
            yield (nx, ny), (dx, dy)


def bfs_smooth_step_to_goal(start, goal, heading, blocked, width, height, prefer_vertical=False):
    """Shortest path with minimum turns so the snake travels in clean straight runs."""
    best = {start: (0, 0)}
    q = deque([(start, heading, None, 0, 0)])
    goal_best = None
    best_first_step = None

    while q:
        curr, cur_dir, first_step, dist, turns = q.popleft()
        if goal_best is not None and dist >= goal_best[0]:
            continue

        for nxt, nxt_dir in neighbors(curr, width, height, cur_dir, prefer_vertical):
            if nxt in blocked:
                continue
            nd = dist + 1
            nt = turns + (0 if nxt_dir == cur_dir else 1)
            step = nxt if first_step is None else first_step

            if nxt == goal:
                if goal_best is None or (nd, nt) < goal_best:
                    goal_best = (nd, nt)
                    best_first_step = step
                continue

            prev = best.get(nxt)
            if prev is None or (nd, nt) < prev:
                best[nxt] = (nd, nt)
                q.append((nxt, nxt_dir, step, nd, nt))

    return best_first_step


def bfs_pick_next_target(start, heading, targets, blocked, width, height, rng, prefer_vertical=False):
    """Pick cleanly from the 2-3 nearest reachable targets so routes stay natural yet varied."""
    q = deque([(start, heading)])
    visited = {start}
    found = []
    while q and len(found) < 3:
        curr, cur_dir = q.popleft()
        for nxt, nxt_dir in neighbors(curr, width, height, cur_dir, prefer_vertical):
            if nxt in visited or nxt in blocked:
                continue
            visited.add(nxt)
            if nxt in targets:
                found.append(nxt)
                if len(found) >= 3:
                    break
            q.append((nxt, nxt_dir))

    if not found:
        return None
    if len(found) == 1 or rng.random() < 0.65:
        return found[0]
    return rng.choice(found[1:])


def flood_fill_count(start, blocked, width, height, limit=80):
    q = deque([start])
    visited = {start}
    while q and len(visited) < limit:
        curr = q.popleft()
        for nxt, _ in neighbors(curr, width, height):
            if nxt in visited or nxt in blocked:
                continue
            visited.add(nxt)
            q.append(nxt)
    return len(visited)


def random_start_snake(width, height, real_targets, rng, round_idx):
    """Vary starting edge and row per round while avoiding spawning on top of active squares."""
    rows = list(range(1, height - 1))
    rng.shuffle(rows)
    start_right = round_idx % 2 == 1

    best_snake = None
    best_overlap = 999
    for row in rows:
        if start_right and width >= 6:
            cand = [(width - 3, row), (width - 2, row), (width - 1, row)]
        else:
            cand = [(2, row), (1, row), (0, row)]
        overlap = sum(1 for c in cand if c in real_targets)
        if overlap == 0:
            return cand
        if overlap < best_overlap:
            best_overlap = overlap
            best_snake = cand
    return best_snake


def spawn_random_apples(width, height, existing_targets, forbidden, rng, desired_total=12):
    """Spawn well-spaced apples across the grid when contributions are 0 or sparse."""
    apples = set()
    candidates = [
        (x, y)
        for x in range(2, width - 2)
        for y in range(0, height)
        if (x, y) not in existing_targets and (x, y) not in forbidden
    ]
    rng.shuffle(candidates)
    for pt in candidates:
        if len(existing_targets) + len(apples) >= desired_total:
            break
        if all(abs(pt[0] - ax) + abs(pt[1] - ay) >= 5 for ax, ay in apples):
            apples.add(pt)
    for pt in candidates:
        if len(existing_targets) + len(apples) >= desired_total:
            break
        apples.add(pt)
    return apples


def cell_points(cell, counts):
    """Return actual GitHub contribution count for a cell (or 1 for bonus apples)."""
    x, y = cell
    return counts[y][x] if counts[y][x] > 0 else 1


def seek_self_bonk(snake, frames, targets, eaten_at, counts, width, height, rng, max_len=MAX_LEN):
    """Steer the snake cleanly into a tight loop so it bonks into its own body."""
    prefer_cw = rng.random() < 0.5
    bonus_score = 0
    for _ in range(14):
        head = snake[0]
        neck = snake[1]
        body_targets = set(snake[2:-1])

        for nb, _ in neighbors(head, width, height):
            if nb in body_targets:
                return nb, bonus_score

        dx = head[0] - neck[0]
        dy = head[1] - neck[1]
        cw = (-dy, dx)
        ccw = (dy, -dx)
        straight = (dx, dy)

        blocked = set(snake[:-1])
        turn_candidates = [cw, ccw] if prefer_cw else [ccw, cw]
        if head[1] >= height - 2:
            turn_candidates.sort(key=lambda d: d[1])
        elif head[1] <= 1:
            turn_candidates.sort(key=lambda d: -d[1])

        chosen = None
        for tdx, tdy in turn_candidates + [straight]:
            nxt = (head[0] + tdx, head[1] + tdy)
            if 0 <= nxt[0] < width and 0 <= nxt[1] < height and nxt not in blocked:
                chosen = nxt
                break

        if chosen is None:
            for nb, _ in neighbors(head, width, height):
                if nb != neck:
                    return nb, bonus_score
            return (head[0] + dx, head[1] + dy), bonus_score

        step_idx = len(frames)
        will_eat = chosen in targets
        if will_eat:
            targets.remove(chosen)
            eaten_at[chosen] = step_idx
            bonus_score += cell_points(chosen, counts)

        if will_eat and len(snake) < max_len:
            snake = [chosen] + snake
        else:
            snake = [chosen] + snake[:-1]
        frames.append(list(snake))

    head, neck = snake[0], snake[1]
    return (head[0] + (head[0] - neck[0]), head[1] + (head[1] - neck[1])), bonus_score


def simulate_round(grid, counts, rng, round_idx, max_len=MAX_LEN, max_eat_steps=MAX_EAT_STEPS):
    height = len(grid)
    width = len(grid[0])

    real_targets = {(x, y) for y in range(height) for x in range(width) if grid[y][x] > 0}
    snake = random_start_snake(width, height, real_targets, rng, round_idx)
    forbidden = set(snake)
    prefer_vertical = (round_idx % 2 == 1)

    apples = set()
    if len(real_targets) == 0:
        apples = spawn_random_apples(width, height, real_targets, forbidden, rng, desired_total=12)
    elif len(real_targets) < 6:
        apples = spawn_random_apples(width, height, real_targets, forbidden, rng, desired_total=8)

    targets = set(real_targets) | set(apples)
    eaten_at = {}
    score = 0
    for cell in snake:
        if cell in targets:
            targets.remove(cell)
            eaten_at[cell] = 0
            score += cell_points(cell, counts)

    frames = [list(snake)]
    current_goal = None

    for step in range(1, max_eat_steps + 1):
        if not targets:
            break

        head = snake[0]
        neck = snake[1]
        heading = (head[0] - neck[0], head[1] - neck[1])
        blocked = set(snake[:-1])

        if current_goal is None or current_goal not in targets:
            current_goal = bfs_pick_next_target(
                head, heading, targets, blocked, width, height, rng, prefer_vertical
            )

        candidate = None
        if current_goal is not None:
            candidate = bfs_smooth_step_to_goal(
                head, current_goal, heading, blocked, width, height, prefer_vertical
            )
            if candidate is None:
                current_goal = bfs_pick_next_target(
                    head, heading, targets, blocked, width, height, rng, prefer_vertical
                )
                if current_goal is not None:
                    candidate = bfs_smooth_step_to_goal(
                        head, current_goal, heading, blocked, width, height, prefer_vertical
                    )

        if candidate is not None and len(snake) > 10:
            will_grow = candidate in targets and len(snake) < max_len
            future_body = set([candidate] + (snake if will_grow else snake[:-1]))
            space = flood_fill_count(candidate, future_body - {candidate}, width, height, limit=len(snake))
            if space < min(len(snake) // 2, 12) and len(targets) > 1:
                candidate = None

        if candidate is None:
            best_move = None
            best_score = -1
            for nxt, nxt_dir in neighbors(head, width, height, heading, prefer_vertical):
                if nxt in blocked:
                    continue
                future_body = set([nxt] + snake[:-1])
                open_space = flood_fill_count(nxt, future_body - {nxt}, width, height, limit=80)
                if nxt in targets:
                    open_space += 4
                if nxt_dir == heading:
                    open_space += 2
                if open_space > best_score:
                    best_score = open_space
                    best_move = nxt
            candidate = best_move

        if candidate is None:
            break

        will_eat = candidate in targets
        if will_eat:
            targets.remove(candidate)
            eaten_at[candidate] = step
            score += cell_points(candidate, counts)
            if candidate == current_goal:
                current_goal = None

        if will_eat and len(snake) < max_len:
            snake = [candidate] + snake
        else:
            snake = [candidate] + snake[:-1]

        frames.append(list(snake))

    bonk_target, bonk_score = seek_self_bonk(
        snake, frames, targets, eaten_at, counts, width, height, rng, max_len=max_len
    )
    score += bonk_score

    return {
        "frames": frames,
        "eaten_at": eaten_at,
        "apples": apples,
        "bonk_target": bonk_target,
        "eaten_count": len(eaten_at),
        "score": score,
    }


def cell_center(x, y):
    return PAD_X + x * PITCH + CELL / 2.0, PAD_Y + y * PITCH + CELL / 2.0


def direction_angle(p_from, p_to):
    dx = p_to[0] - p_from[0]
    dy = p_to[1] - p_from[1]
    if dx > 0:
        return 0
    if dy > 0:
        return 90
    if dx < 0:
        return 180
    if dy < 0:
        return 270
    return 0


def format_keytimes(times, total_dur):
    """Normalize times to [0, 1] with strictly increasing 5-decimal values for Safari SMIL."""
    raw = [max(0.0, min(1.0, t / total_dur)) for t in times]
    raw[0] = 0.0
    raw[-1] = 1.0
    out = [0.0]
    for i in range(1, len(raw) - 1):
        val = max(raw[i], out[-1] + 0.00002)
        val = min(val, 0.99998)
        out.append(val)
    if len(raw) > 1:
        out.append(1.0)
    return ";".join(f"{v:.5f}" for v in out)


def polyline_str(coords, max_seg):
    pts = list(coords)
    while len(pts) < max_seg:
        pts.append(pts[-1])
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)


def build_pixel_text_rects(text, center_x, top_y, px=6.2, py=6.4, gap_cols=1.4):
    """Render crisp 8-bit pixel text as merged SVG <rect> runs (works identically on all OSes)."""
    glyphs = [PIXEL_FONT[ch] for ch in text]
    total_cols = sum(len(g[0]) for g in glyphs) + gap_cols * (len(glyphs) - 1)
    start_x = center_x - (total_cols * px) / 2.0

    rects = []
    cur_col = 0.0
    for g in glyphs:
        g_w = len(g[0])
        for row_idx, row in enumerate(g):
            col = 0
            while col < g_w:
                if row[col] == "#":
                    run_start = col
                    while col < g_w and row[col] == "#":
                        col += 1
                    run_len = col - run_start
                    rx = start_x + (cur_col + run_start) * px
                    ry = top_y + row_idx * py
                    rw = run_len * px + 0.25
                    rh = py + 0.25
                    rects.append(f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" />')
                else:
                    col += 1
        cur_col += g_w + gap_cols
    return "".join(rects)


def build_svg(grid, rounds, theme_name):
    theme = THEMES[theme_name]
    height = len(grid)
    width = len(grid[0])
    svg_w = PAD_X * 2 + width * PITCH
    svg_h = PAD_Y * 2 + height * PITCH
    cx_mid = svg_w / 2.0
    cy_mid = svg_h / 2.0

    global_max_seg = max(len(f) for rd in rounds for f in rd["frames"])

    # Balanced snake speed + slow dissolve-to-black Game Over + full-screen flip/fold transition
    unfold_x_dur = 0.30
    unfold_y_dur = 0.45
    unfold_dur = unfold_x_dur + unfold_y_dur
    bonk_peak_off = 0.11
    bonk_recoil_off = 0.25
    post_bonk_pause = 0.35
    black_dissolve_dur = 1.55
    gameover_hold = 2.15
    fold_y_dur = 0.55
    fold_x_dur = 0.45
    hidden_pause = 0.38

    timeline = []
    cursor = 0.0
    for rd in rounds:
        n_frames = len(rd["frames"])
        step_dur = max(0.108, min(0.138, 16.5 / max(1, n_frames - 1)))
        t_start = cursor
        t_move_start = t_start + unfold_dur
        t_move_end = t_move_start + (n_frames - 1) * step_dur
        t_bonk_peak = t_move_end + bonk_peak_off
        t_bonk_recoil = t_move_end + bonk_recoil_off
        t_black_start = t_bonk_recoil + post_bonk_pause
        t_black_full = t_black_start + black_dissolve_dur
        t_fold_start = t_black_full + gameover_hold
        t_fold_mid = t_fold_start + fold_y_dur
        t_fold_end = t_fold_mid + fold_x_dur
        t_end = t_fold_end + hidden_pause
        t_reset = t_fold_end + hidden_pause * 0.5

        timeline.append(
            {
                "rd": rd,
                "step_dur": step_dur,
                "t_start": t_start,
                "t_move_start": t_move_start,
                "t_move_end": t_move_end,
                "t_bonk_peak": t_bonk_peak,
                "t_bonk_recoil": t_bonk_recoil,
                "t_black_start": t_black_start,
                "t_black_full": t_black_full,
                "t_fold_start": t_fold_start,
                "t_fold_mid": t_fold_mid,
                "t_fold_end": t_fold_end,
                "t_reset": t_reset,
                "t_end": t_end,
            }
        )
        cursor = t_end

    t_total = cursor

    # 1. Full-screen fold/flip transform & visibility (opacity=0 at t=0 and t=t_total -> zero flash)
    screen_scale_times = []
    screen_scale_vals = []
    screen_vis_times = []
    screen_vis_vals = []
    crease_times = []
    crease_vals = []

    for tl in timeline:
        ts = tl["t_start"]
        tf_s = tl["t_fold_start"]
        tf_m = tl["t_fold_mid"]
        tf_e = tl["t_fold_end"]
        te = tl["t_end"]

        screen_scale_times.extend([ts, ts + 0.02, ts + unfold_x_dur, ts + unfold_dur])
        screen_scale_vals.extend(["0 0", "0 0.025", "1 0.025", "1 1"])

        screen_vis_times.extend([ts, ts + 0.02, tf_e, tf_e + 0.02])
        screen_vis_vals.extend(["0", "1", "1", "0"])

        screen_scale_times.extend([tf_s, tf_m, tf_e, te])
        screen_scale_vals.extend(["1 1", "1 0.025", "0 0.025", "0 0"])

        crease_times.extend(
            [ts, ts + unfold_x_dur * 0.8, ts + unfold_dur * 0.75, tf_m - 0.12, tf_m, tf_e, te]
        )
        crease_vals.extend(["0", "0.9", "0", "0", "0.95", "0", "0"])

    if screen_vis_times[-1] < t_total:
        screen_vis_times.append(t_total)
        screen_vis_vals.append("0")

    screen_scale_kt = format_keytimes(screen_scale_times, t_total)
    screen_vis_kt = format_keytimes(screen_vis_times, t_total)
    crease_kt = format_keytimes(crease_times, t_total)

    # 2. Grid cells (reset cleanly while folded shut between rounds)
    cell_elements = []
    empty_color = theme["levels"][0]
    for y in range(height):
        for x in range(width):
            lvl = grid[y][x]
            rx = PAD_X + x * PITCH
            ry = PAD_Y + y * PITCH
            base_color = theme["levels"][lvl]

            events = [(0.0, base_color)]
            eaten_any = False
            for idx, tl in enumerate(timeline):
                eaten_at = tl["rd"]["eaten_at"]
                if (x, y) in eaten_at and lvl > 0:
                    eaten_any = True
                    t_eat = tl["t_move_start"] + eaten_at[(x, y)] * tl["step_dur"]
                    events.append((t_eat, empty_color))
                    if idx + 1 < len(timeline):
                        events.append((tl["t_reset"], base_color))

            if eaten_any:
                events.append((t_total, events[-1][1]))
                c_times = [e[0] for e in events]
                c_vals = ";".join(e[1] for e in events)
                c_kt = format_keytimes(c_times, t_total)
                cell_elements.append(
                    f'  <rect x="{rx}" y="{ry}" width="{CELL}" height="{CELL}" rx="2.5" fill="{base_color}">'
                    f'<animate attributeName="fill" values="{c_vals}" keyTimes="{c_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />'
                    f"</rect>"
                )
            else:
                cell_elements.append(
                    f'  <rect x="{rx}" y="{ry}" width="{CELL}" height="{CELL}" rx="2.5" fill="{base_color}" />'
                )

    # 3. Bonus apples (per round, visible only during that round until eaten)
    apple_elements = []
    for idx, tl in enumerate(timeline):
        apples = tl["rd"]["apples"]
        eaten_at = tl["rd"]["eaten_at"]
        t_on = 0.0 if idx == 0 else timeline[idx - 1]["t_reset"]
        t_off = tl["t_reset"] if idx + 1 < len(timeline) else t_total

        for (ax, ay) in sorted(apples):
            cx, cy = cell_center(ax, ay)
            a_times = [0.0]
            a_vals = ["1" if idx == 0 else "0"]
            if idx > 0:
                a_times.append(t_on)
                a_vals.append("1")
            if (ax, ay) in eaten_at:
                t_eat = tl["t_move_start"] + eaten_at[(ax, ay)] * tl["step_dur"]
                a_times.append(t_eat)
                a_vals.append("0")
            elif idx + 1 < len(timeline):
                a_times.append(t_off)
                a_vals.append("0")
            a_times.append(t_total)
            a_vals.append(a_vals[-1])
            a_kt = format_keytimes(a_times, t_total)
            apple_elements.append(
                f'  <g opacity="{a_vals[0]}">'
                f'<animate attributeName="opacity" values="{";".join(a_vals)}" keyTimes="{a_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />'
                f'<circle cx="{cx:.1f}" cy="{cy + 0.6:.1f}" r="4.2" fill="{theme["apple"]}" />'
                f'<ellipse cx="{cx + 1.2:.1f}" cy="{cy - 4.0:.1f}" rx="2.0" ry="1.1" transform="rotate(-25 {cx + 1.2:.1f} {cy - 4.0:.1f})" fill="{theme["apple_leaf"]}" />'
                f"</g>"
            )

    # 4. Solid continuous blue snake body, head translation, head rotation, eyes, and overlays
    body_times = []
    body_values = []
    head_pos_vals = []
    rot_times = []
    rot_vals = []
    alive_times = [0.0]
    alive_vals = ["1"]
    dead_times = [0.0]
    dead_vals = ["0"]

    black_times = [0.0]
    black_vals = ["0"]

    spark_elements = []
    gameover_elements = []
    pixel_go_rects = build_pixel_text_rects("GAME OVER", cx_mid, cy_mid - 28.0)

    for idx, tl in enumerate(timeline):
        rd = tl["rd"]
        frames = rd["frames"]
        bonk_target = rd["bonk_target"]
        n_frames = len(frames)
        step_dur = tl["step_dur"]

        first_coords = [cell_center(x, y) for (x, y) in frames[0]]
        first_poly = polyline_str(first_coords, global_max_seg)
        first_head = f"{first_coords[0][0]:.1f} {first_coords[0][1]:.1f}"

        t_pose_start = 0.0 if idx == 0 else timeline[idx - 1]["t_reset"]
        body_times.append(t_pose_start)
        body_values.append(first_poly)
        head_pos_vals.append(first_head)

        for i, f in enumerate(frames):
            t_f = tl["t_move_start"] + i * step_dur
            coords = [cell_center(x, y) for (x, y) in f]
            body_times.append(t_f)
            body_values.append(polyline_str(coords, global_max_seg))
            head_pos_vals.append(f"{coords[0][0]:.1f} {coords[0][1]:.1f}")

        last_coords = [cell_center(x, y) for (x, y) in frames[-1]]
        last_head_xy = last_coords[0]
        bonk_xy = cell_center(*bonk_target)
        lunge_xy = (
            last_head_xy[0] + (bonk_xy[0] - last_head_xy[0]) * 0.42,
            last_head_xy[1] + (bonk_xy[1] - last_head_xy[1]) * 0.42,
        )
        impact_xy = (
            (last_head_xy[0] + bonk_xy[0]) / 2.0,
            (last_head_xy[1] + bonk_xy[1]) / 2.0,
        )
        lunge_poly = polyline_str([lunge_xy] + last_coords[1:], global_max_seg)
        last_poly = polyline_str(last_coords, global_max_seg)

        body_times.extend([tl["t_bonk_peak"], tl["t_bonk_recoil"], tl["t_fold_end"]])
        body_values.extend([lunge_poly, last_poly, last_poly])
        head_pos_vals.extend(
            [
                f"{lunge_xy[0]:.1f} {lunge_xy[1]:.1f}",
                f"{last_head_xy[0]:.1f} {last_head_xy[1]:.1f}",
                f"{last_head_xy[0]:.1f} {last_head_xy[1]:.1f}",
            ]
        )

        round_angles = []
        for t_i, f in enumerate(frames):
            if t_i + 1 < n_frames:
                round_angles.append(direction_angle(f[0], frames[t_i + 1][0]))
            else:
                round_angles.append(direction_angle(f[0], bonk_target))

        rot_times.append(t_pose_start)
        rot_vals.append(str(round_angles[0]))
        for t_i in range(1, n_frames):
            if round_angles[t_i] != round_angles[t_i - 1]:
                rot_times.append(tl["t_move_start"] + t_i * step_dur)
                rot_vals.append(str(round_angles[t_i]))

        alive_times.append(tl["t_bonk_peak"])
        alive_vals.append("0")
        dead_times.append(tl["t_bonk_peak"])
        dead_vals.append("1")
        if idx + 1 < len(timeline):
            alive_times.append(tl["t_reset"])
            alive_vals.append("1")
            dead_times.append(tl["t_reset"])
            dead_vals.append("0")

        # Slow full-screen dissolve to pure black before the fold/flip animation
        black_times.extend([tl["t_black_start"], tl["t_black_full"], tl["t_fold_end"] + 0.02])
        black_vals.extend(["0", "1", "1"])
        if idx + 1 < len(timeline):
            black_times.append(tl["t_reset"])
            black_vals.append("0")

        # Per-round impact spark
        sp_kt = format_keytimes(
            [0.0, tl["t_bonk_peak"] - 0.01, tl["t_bonk_peak"], tl["t_bonk_peak"] + 0.50, tl["t_black_start"] + 0.40, t_total],
            t_total,
        )
        spark_elements.append(
            f'        <g transform="translate({impact_xy[0]:.1f} {impact_xy[1]:.1f})" opacity="0">'
            f'<animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="{sp_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />'
            f'<path d="M 0 -11 L 2.2 -3.2 L 10 -6 L 4.2 0 L 10 6 L 2.2 3.2 L 0 11 L -2.2 3.2 L -10 6 L -4.2 0 L -10 -6 L -2.2 -3.2 Z" fill="{theme["spark"]}" />'
            f"</g>"
        )

        # Retro 8-bit chromatic-aberration GAME OVER + actual eaten contribution score
        score_label = f"SCORE  {rd['score']}"
        t_go_in = tl["t_black_start"] + black_dissolve_dur * 0.55
        t_go_full = tl["t_black_full"] + 0.25
        go_times = [0.0, t_go_in, t_go_full, tl["t_fold_end"] + 0.02, tl["t_reset"], t_total]
        go_vals = "0;0;1;1;0;0"
        go_kt = format_keytimes(go_times, t_total)
        gameover_elements.append(
            f'        <g opacity="0">'
            f'<animate attributeName="opacity" values="{go_vals}" keyTimes="{go_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />'
            f'<g transform="translate(-2.4 -1.0)" fill="#00e5ff" opacity="0.88">{pixel_go_rects}</g>'
            f'<g transform="translate(2.4 1.0)" fill="#ff2a6d" opacity="0.88">{pixel_go_rects}</g>'
            f'<g fill="#ffffff">{pixel_go_rects}</g>'
            f'<text x="{cx_mid:.1f}" y="{cy_mid + 30:.1f}" text-anchor="middle" fill="#cbd5e1" class="go-score">{score_label}</text>'
            f"</g>"
        )

    body_times.append(t_total)
    body_values.append(body_values[-1])
    head_pos_vals.append(head_pos_vals[-1])
    rot_times.append(t_total)
    rot_vals.append(rot_vals[-1])
    alive_times.append(t_total)
    alive_vals.append(alive_vals[-1])
    dead_times.append(t_total)
    dead_vals.append(dead_vals[-1])
    black_times.append(t_total)
    black_vals.append(black_vals[-1])

    body_kt = format_keytimes(body_times, t_total)
    rot_kt = format_keytimes(rot_times, t_total)
    alive_kt = format_keytimes(alive_times, t_total)
    dead_kt = format_keytimes(dead_times, t_total)
    black_kt = format_keytimes(black_times, t_total)

    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" role="img" aria-label="Blue growing GitHub contribution snake with retro Game Over dissolve and fold transition">',
        "  <style>",
        "    .tongue { animation: tongue-flicker 0.8s ease-in-out infinite; transform-origin: 6px 0px; }",
        "    @keyframes tongue-flicker { 0%, 60%, 100% { transform: scaleX(0.2); opacity: 0.2; } 72%, 88% { transform: scaleX(1); opacity: 1; } }",
        "    .go-score { font: 700 13px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; letter-spacing: 3px; }",
        "  </style>",
        f'  <g transform="translate({cx_mid:.1f} {cy_mid:.1f})">',
        '    <g opacity="0">',
        f'      <animate attributeName="opacity" values="{";".join(screen_vis_vals)}" keyTimes="{screen_vis_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'      <animateTransform attributeName="transform" type="scale" values="{";".join(screen_scale_vals)}" keyTimes="{screen_scale_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'      <g transform="translate({-cx_mid:.1f} {-cy_mid:.1f})">',
        "        <g>",
        *cell_elements,
        *apple_elements,
        "        </g>",
        "        <g>",
        f'          <polyline fill="none" stroke="{theme["body"]}" stroke-width="10.4" stroke-linecap="round" stroke-linejoin="round" points="{body_values[0]}">',
        f'            <animate attributeName="points" values="{";".join(body_values)}" keyTimes="{body_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "          </polyline>",
        "          <g>",
        f'            <animateTransform attributeName="transform" type="translate" values="{";".join(head_pos_vals)}" keyTimes="{body_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "            <g>",
        f'              <animateTransform attributeName="transform" type="rotate" values="{";".join(rot_vals)}" keyTimes="{rot_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "              <g>",
        f'                <animate attributeName="opacity" values="{";".join(alive_vals)}" keyTimes="{alive_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'                <path class="tongue" d="M 6 0 L 12 0 L 15 -2.2 M 12 0 L 15 2.2" stroke="{theme["tongue"]}" stroke-width="1.35" fill="none" stroke-linecap="round" stroke-linejoin="round" />',
        "              </g>",
        f'              <rect x="-6.0" y="-5.6" width="13.2" height="11.2" rx="4.6" fill="{theme["head"]}" />',
        f'              <rect x="-3.2" y="-2.2" width="5.2" height="4.4" rx="2.0" fill="{theme["head_highlight"]}" opacity="0.35" />',
        "              <g>",
        f'                <animate attributeName="opacity" values="{";".join(alive_vals)}" keyTimes="{alive_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'                <circle cx="3.2" cy="-2.8" r="1.9" fill="{theme["eye_white"]}" />',
        f'                <circle cx="3.9" cy="-2.8" r="0.95" fill="{theme["eye_pupil"]}" />',
        f'                <circle cx="3.2" cy="2.8" r="1.9" fill="{theme["eye_white"]}" />',
        f'                <circle cx="3.9" cy="2.8" r="0.95" fill="{theme["eye_pupil"]}" />',
        "              </g>",
        '              <g opacity="0">',
        f'                <animate attributeName="opacity" values="{";".join(dead_vals)}" keyTimes="{dead_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'                <path d="M 1.8 -4.0 L 4.4 -1.4 M 4.4 -4.0 L 1.8 -1.4 M 1.8 1.4 L 4.4 4.0 M 4.4 1.4 L 1.8 4.0" stroke="{theme["x_eye"]}" stroke-width="1.4" stroke-linecap="round" />',
        "              </g>",
        "            </g>",
        "          </g>",
        "        </g>",
        *spark_elements,
        f'        <rect x="0" y="0" width="{svg_w}" height="{svg_h}" rx="8" fill="#000000" opacity="0">',
        f'          <animate attributeName="opacity" values="{";".join(black_vals)}" keyTimes="{black_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "        </rect>",
        *gameover_elements,
        "      </g>",
        "    </g>",
        "  </g>",
        f'  <line x1="{PAD_X}" y1="{cy_mid:.1f}" x2="{svg_w - PAD_X}" y2="{cy_mid:.1f}" stroke="{theme["crease"]}" stroke-width="2" stroke-linecap="round" opacity="0">',
        f'    <animate attributeName="opacity" values="{";".join(crease_vals)}" keyTimes="{crease_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "  </line>",
        "</svg>",
    ]
    return "\n".join(svg_parts)


def main():
    username = os.environ.get("GITHUB_REPOSITORY_OWNER") or (sys.argv[1] if len(sys.argv) > 1 else "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not username or not token:
        print("Error: GITHUB_REPOSITORY_OWNER and GITHUB_TOKEN must be set.", file=sys.stderr)
        sys.exit(1)

    rng = random.Random()
    grid, counts = fetch_contributions(username, token)
    rounds = [simulate_round(grid, counts, rng, i) for i in range(NUM_ROUNDS)]

    os.makedirs("dist", exist_ok=True)
    light_svg = build_svg(grid, rounds, "light")
    dark_svg = build_svg(grid, rounds, "dark")

    with open("dist/github-contribution-grid-snake.svg", "w", encoding="utf-8") as f:
        f.write(light_svg)
    with open("dist/github-contribution-grid-snake-dark.svg", "w", encoding="utf-8") as f:
        f.write(dark_svg)

    summary = ", ".join(
        f"R{i+1}: {len(rd['frames'])} steps / {rd['eaten_count']} cells / score {rd['score']}"
        for i, rd in enumerate(rounds)
    )
    print(f"Generated retro Game Over snake SVGs for {username} ({summary}).")


if __name__ == "__main__":
    main()
