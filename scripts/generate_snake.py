#!/usr/bin/env python3
"""
Generate light and dark animated GitHub Contribution Snake SVGs.
- Starts at 3 segments and grows as it eats contribution cells
- Renders a tapered, scaled snake body with directional eyes and a flickering forked tongue
- Zero external dependencies (Python 3 standard library only)
"""

from collections import deque
import json
import os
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
        "head": "#15803d",
        "head_highlight": "#22c55e",
        "body_start": (22, 163, 74),
        "body_end": (20, 83, 45),
        "eye_white": "#ffffff",
        "eye_pupil": "#0f172a",
        "tongue": "#ef4444",
    },
    "dark": {
        "levels": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
        "head": "#4ade80",
        "head_highlight": "#86efac",
        "body_start": (34, 197, 94),
        "body_end": (21, 128, 61),
        "eye_white": "#f8fafc",
        "eye_pupil": "#0d1117",
        "tongue": "#fb7185",
    },
}

PITCH = 14
CELL = 10
PAD_X = 16
PAD_Y = 16
MAX_LEN = 42
MAX_STEPS = 420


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

    for x, week in enumerate(weeks):
        for day in week["contributionDays"]:
            y = int(day["weekday"])
            grid[y][x] = LEVEL_MAP.get(day["contributionLevel"], 0)

    return grid


def neighbors(pos, width, height):
    x, y = pos
    for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < width and 0 <= ny < height:
            yield (nx, ny)


def bfs_nearest_target(start, targets, blocked, width, height):
    q = deque([(start, None)])
    visited = {start}
    while q:
        curr, first_step = q.popleft()
        for nxt in neighbors(curr, width, height):
            if nxt in visited or nxt in blocked:
                continue
            step = nxt if first_step is None else first_step
            if nxt in targets:
                return step
            visited.add(nxt)
            q.append((nxt, step))
    return None


def flood_fill_count(start, blocked, width, height, limit=80):
    q = deque([start])
    visited = {start}
    while q and len(visited) < limit:
        curr = q.popleft()
        for nxt in neighbors(curr, width, height):
            if nxt in visited or nxt in blocked:
                continue
            visited.add(nxt)
            q.append(nxt)
    return len(visited)


def simulate_snake(grid, max_len=MAX_LEN, max_steps=MAX_STEPS):
    height = len(grid)
    width = len(grid[0])
    targets = {(x, y) for y in range(height) for x in range(width) if grid[y][x] > 0}

    snake = [(2, 3), (1, 3), (0, 3)]
    eaten_at = {}
    for cell in snake:
        if cell in targets:
            targets.remove(cell)
            eaten_at[cell] = 0

    frames = [list(snake)]

    # If the user has no active cells yet, do a short patrol so the animation still moves
    if not targets:
        for step in range(1, min(60, width - 3)):
            nxt = (snake[0][0] + 1, snake[0][1])
            snake = [nxt] + snake[:-1]
            frames.append(list(snake))
        return frames, eaten_at

    for step in range(1, max_steps + 1):
        if not targets:
            break

        head = snake[0]
        blocked = set(snake[:-1])
        candidate = bfs_nearest_target(head, targets, blocked, width, height)

        # Safety check: avoid stepping into a tight dead end when long
        if candidate is not None and len(snake) > 10:
            will_grow = candidate in targets and len(snake) < max_len
            future_body = set([candidate] + (snake if will_grow else snake[:-1]))
            space = flood_fill_count(candidate, future_body - {candidate}, width, height, limit=len(snake))
            if space < min(len(snake) // 2, 12) and len(targets) > 1:
                candidate = None

        if candidate is None:
            # Fallback: pick legal move with the most open space
            best_move = None
            best_score = -1
            for nxt in neighbors(head, width, height):
                if nxt in blocked:
                    continue
                future_body = set([nxt] + snake[:-1])
                score = flood_fill_count(nxt, future_body - {nxt}, width, height, limit=80)
                if nxt in targets:
                    score += 2
                if score > best_score:
                    best_score = score
                    best_move = nxt
            candidate = best_move

        if candidate is None:
            break

        will_eat = candidate in targets
        if will_eat:
            targets.remove(candidate)
            eaten_at[candidate] = step

        if will_eat and len(snake) < max_len:
            snake = [candidate] + snake
        else:
            snake = [candidate] + snake[:-1]

        frames.append(list(snake))

    return frames, eaten_at


def cell_center(x, y):
    return PAD_X + x * PITCH + CELL / 2.0, PAD_Y + y * PITCH + CELL / 2.0


def lerp_color(c1, c2, t):
    r = int(round(c1[0] + (c2[0] - c1[0]) * t))
    g = int(round(c1[1] + (c2[1] - c1[1]) * t))
    b = int(round(c1[2] + (c2[2] - c1[2]) * t))
    return f"#{r:02x}{g:02x}{b:02x}"


def reduce_keyframes(states):
    """Drop intermediate frames where position moves linearly and visibility is unchanged."""
    n = len(states)
    if n <= 2:
        return list(range(n))

    kept = [0]
    for i in range(1, n - 1):
        px, py, pv = states[i - 1]
        cx, cy, cv = states[i]
        nx, ny, nv = states[i + 1]

        if pv != cv or cv != nv:
            kept.append(i)
            continue

        dx1, dy1 = cx - px, cy - py
        dx2, dy2 = nx - cx, ny - cy
        if dx1 != dx2 or dy1 != dy2:
            kept.append(i)

    kept.append(n - 1)
    return kept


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


def build_svg(grid, frames, eaten_at, theme_name):
    theme = THEMES[theme_name]
    height = len(grid)
    width = len(grid[0])
    svg_w = PAD_X * 2 + width * PITCH
    svg_h = PAD_Y * 2 + height * PITCH

    total_frames = len(frames)
    denom = max(1, total_frames - 1)
    duration = max(12.0, min(38.0, total_frames * 0.085))
    max_seg = max(len(f) for f in frames)

    css_rules = [
        f".tongue {{ animation: tongue-flicker 0.85s ease-in-out infinite; transform-origin: 7px 0px; }}",
        "@keyframes tongue-flicker { 0%, 60%, 100% { transform: scaleX(0.25); opacity: 0.2; } 72%, 88% { transform: scaleX(1.05); opacity: 1; } }",
    ]

    # 1. Grid cells (fade to empty color when eaten)
    cell_rects = []
    empty_color = theme["levels"][0]
    for y in range(height):
        for x in range(width):
            lvl = grid[y][x]
            rx = PAD_X + x * PITCH
            ry = PAD_Y + y * PITCH
            base_color = theme["levels"][lvl]
            if (x, y) in eaten_at and lvl > 0:
                eat_step = eaten_at[(x, y)]
                pct = (eat_step / denom) * 100.0
                p_before = max(0.0, pct - 0.05)
                cls = f"c-{x}-{y}"
                css_rules.append(
                    f".{cls} {{ animation: k-{cls} {duration:.2f}s linear infinite; }}"
                )
                css_rules.append(
                    f"@keyframes k-{cls} {{"
                    f"0%, {p_before:.2f}% {{ fill: {base_color}; }} "
                    f"{pct:.2f}%, 99.4% {{ fill: {empty_color}; }} "
                    f"100% {{ fill: {base_color}; }}"
                    f"}}"
                )
                cell_rects.append(
                    f'  <rect class="{cls}" x="{rx}" y="{ry}" width="{CELL}" height="{CELL}" rx="2.5" fill="{base_color}" />'
                )
            else:
                cell_rects.append(
                    f'  <rect x="{rx}" y="{ry}" width="{CELL}" height="{CELL}" rx="2.5" fill="{base_color}" />'
                )

    # 2. Body segments (rendered tail-to-neck so head sits on top)
    body_elements = []
    for seg_idx in range(max_seg - 1, 0, -1):
        states = []
        for f in frames:
            if seg_idx < len(f):
                gx, gy = f[seg_idx]
                cx, cy = cell_center(gx, gy)
                states.append((cx, cy, 1))
            else:
                gx, gy = f[-1]
                cx, cy = cell_center(gx, gy)
                states.append((cx, cy, 0))

        kept = reduce_keyframes(states)
        kf_parts = []
        for idx in kept:
            cx, cy, vis = states[idx]
            pct = (idx / denom) * 100.0
            kf_parts.append(
                f"{pct:.2f}% {{ transform: translate({cx:.1f}px, {cy:.1f}px); opacity: {vis}; }}"
            )

        frac = seg_idx / max(1, max_seg - 1)
        radius = 7.1 - 3.6 * (frac ** 1.55)
        color = lerp_color(theme["body_start"], theme["body_end"], frac)
        scale_dot = theme["head_highlight"] if seg_idx % 2 == 1 else theme["body_end"]
        scale_color = scale_dot if isinstance(scale_dot, str) else lerp_color(theme["body_start"], theme["body_end"], min(1.0, frac + 0.15))

        cls = f"s{seg_idx}"
        css_rules.append(f".{cls} {{ animation: k-{cls} {duration:.2f}s linear infinite; }}")
        css_rules.append(f"@keyframes k-{cls} {{ {' '.join(kf_parts)} }}")

        if radius >= 4.8:
            body_elements.append(
                f'  <g class="{cls}">'
                f'<circle cx="0" cy="0" r="{radius:.2f}" fill="{color}" />'
                f'<circle cx="0" cy="0" r="{radius * 0.32:.2f}" fill="{scale_color}" opacity="0.35" />'
                f"</g>"
            )
        else:
            body_elements.append(
                f'  <g class="{cls}"><circle cx="0" cy="0" r="{radius:.2f}" fill="{color}" /></g>'
            )

    # 3. Head position (smooth linear translation) & rotation (step-end so it never spins 270deg)
    head_states = []
    head_angles = []
    for t, f in enumerate(frames):
        cx, cy = cell_center(*f[0])
        head_states.append((cx, cy, 1))
        if t + 1 < total_frames:
            ang = direction_angle(f[0], frames[t + 1][0])
        elif len(f) > 1:
            ang = direction_angle(f[1], f[0])
        else:
            ang = 0
        head_angles.append(ang)

    head_kept = reduce_keyframes(head_states)
    head_pos_kf = " ".join(
        f"{(i / denom) * 100.0:.2f}% {{ transform: translate({head_states[i][0]:.1f}px, {head_states[i][1]:.1f}px); }}"
        for i in head_kept
    )
    css_rules.append(f".head-pos {{ animation: k-head-pos {duration:.2f}s linear infinite; }}")
    css_rules.append(f"@keyframes k-head-pos {{ {head_pos_kf} }}")

    rot_stops = [0]
    for t in range(1, total_frames):
        if head_angles[t] != head_angles[t - 1]:
            rot_stops.append(t)
    if rot_stops[-1] != total_frames - 1:
        rot_stops.append(total_frames - 1)

    head_rot_kf = " ".join(
        f"{(i / denom) * 100.0:.2f}% {{ transform: rotate({head_angles[i]}deg); }}"
        for i in rot_stops
    )
    css_rules.append(f".head-rot {{ animation: k-head-rot {duration:.2f}s step-end infinite; }}")
    css_rules.append(f"@keyframes k-head-rot {{ {head_rot_kf} }}")

    head_svg = f"""  <g class="head-pos">
    <g class="head-rot">
      <path class="tongue" d="M 7 0 L 13 0 L 16 -2.4 M 13 0 L 16 2.4" stroke="{theme['tongue']}" stroke-width="1.35" fill="none" stroke-linecap="round" stroke-linejoin="round" />
      <ellipse cx="1" cy="0" rx="8.2" ry="6.7" fill="{theme['head']}" />
      <ellipse cx="-1.2" cy="0" rx="3.4" ry="2.6" fill="{theme['head_highlight']}" opacity="0.45" />
      <circle cx="3.6" cy="-3.1" r="2.1" fill="{theme['eye_white']}" />
      <circle cx="4.3" cy="-3.1" r="1.05" fill="{theme['eye_pupil']}" />
      <circle cx="3.6" cy="3.1" r="2.1" fill="{theme['eye_white']}" />
      <circle cx="4.3" cy="3.1" r="1.05" fill="{theme['eye_pupil']}" />
    </g>
  </g>"""

    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" role="img" aria-label="Growing GitHub contribution snake">',
        "  <style>",
        *[f"    {rule}" for rule in css_rules],
        "  </style>",
        "  <g>",
        *cell_rects,
        "  </g>",
        "  <g>",
        *body_elements,
        head_svg,
        "  </g>",
        "</svg>",
    ]
    return "\n".join(svg_parts)


def main():
    username = os.environ.get("GITHUB_REPOSITORY_OWNER") or (sys.argv[1] if len(sys.argv) > 1 else "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if not username or not token:
        print("Error: GITHUB_REPOSITORY_OWNER and GITHUB_TOKEN must be set.", file=sys.stderr)
        sys.exit(1)

    grid = fetch_contributions(username, token)
    frames, eaten_at = simulate_snake(grid)

    os.makedirs("dist", exist_ok=True)
    light_svg = build_svg(grid, frames, eaten_at, "light")
    dark_svg = build_svg(grid, frames, eaten_at, "dark")

    with open("dist/github-contribution-grid-snake.svg", "w", encoding="utf-8") as f:
        f.write(light_svg)
    with open("dist/github-contribution-grid-snake-dark.svg", "w", encoding="utf-8") as f:
        f.write(dark_svg)

    print(
        f"Generated snake SVGs for {username}: {len(frames)} steps, "
        f"{len(eaten_at)} cells eaten, max length {max(len(fr) for fr in frames)}."
    )


if __name__ == "__main__":
    main()
