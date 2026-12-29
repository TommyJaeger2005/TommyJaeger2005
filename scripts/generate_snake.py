#!/usr/bin/env python3
"""
Generate light and dark animated GitHub Contribution Snake SVGs.
- Solid, continuous blue snake body that grows as it eats contribution cells
- Falls back to spawning red apples if the user has 0 (or very few) contributions
- Intentionally bonks into itself at the end and plays a dissolving Game Over overlay before restarting
- Uses SVG SMIL animations (frame-locked across Safari, Chrome, and Firefox with zero JS)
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
        "banner_bg": "#ffffff",
        "banner_bg_opacity": "0.94",
        "banner_border": "#d0d7de",
        "banner_divider": "#e2e8f0",
        "banner_title": "#0f172a",
        "banner_sub": "#2563eb",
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
        "banner_bg": "#0d1117",
        "banner_bg_opacity": "0.92",
        "banner_border": "#30363d",
        "banner_divider": "#21262d",
        "banner_title": "#e6edf3",
        "banner_sub": "#38bdf8",
    },
}

PITCH = 14
CELL = 10
PAD_X = 16
PAD_Y = 16
MAX_LEN = 36
MAX_EAT_STEPS = 250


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


def spawn_bonus_apples(width, height, existing_targets, forbidden, desired_total=12):
    """Spawn deterministic apples across the grid when contributions are 0 or very sparse."""
    apples = set()
    xs = [int(round(4 + i * (width - 8) / 11.0)) for i in range(12)]
    ys = [1, 5, 2, 4, 1, 5, 3, 1, 5, 2, 4, 3]
    for x, y in zip(xs, ys):
        if len(existing_targets) + len(apples) >= desired_total:
            break
        pt = (max(0, min(width - 1, x)), max(0, min(height - 1, y)))
        if pt not in existing_targets and pt not in forbidden:
            apples.add(pt)
    return apples


def seek_self_bonk(snake, frames, width, height):
    """Steer the snake into its own body for an authentic self-bonk ending."""
    for _ in range(14):
        head = snake[0]
        neck = snake[1]
        body_targets = set(snake[2:-1])

        for nb in neighbors(head, width, height):
            if nb in body_targets:
                return nb

        dx = head[0] - neck[0]
        dy = head[1] - neck[1]
        cw = (-dy, dx)
        ccw = (dy, -dx)
        straight = (dx, dy)

        blocked = set(snake[:-1])
        chosen = None

        turn_candidates = [cw, ccw]
        if head[1] >= height - 2:
            turn_candidates.sort(key=lambda d: d[1])
        elif head[1] <= 1:
            turn_candidates.sort(key=lambda d: -d[1])

        for tdx, tdy in turn_candidates + [straight]:
            nxt = (head[0] + tdx, head[1] + tdy)
            if 0 <= nxt[0] < width and 0 <= nxt[1] < height and nxt not in blocked:
                chosen = nxt
                break

        if chosen is None:
            for nb in neighbors(head, width, height):
                if nb != neck:
                    return nb
            return (head[0] + dx, head[1] + dy)

        snake = [chosen] + snake[:-1]
        frames.append(list(snake))

    head, neck = snake[0], snake[1]
    return (head[0] + (head[0] - neck[0]), head[1] + (head[1] - neck[1]))


def simulate_snake(grid, max_len=MAX_LEN, max_eat_steps=MAX_EAT_STEPS):
    height = len(grid)
    width = len(grid[0])

    real_targets = {(x, y) for y in range(height) for x in range(width) if grid[y][x] > 0}
    snake = [(2, 3), (1, 3), (0, 3)]
    forbidden = set(snake)

    apples = set()
    if len(real_targets) == 0:
        apples = spawn_bonus_apples(width, height, real_targets, forbidden, desired_total=12)
    elif len(real_targets) < 6:
        apples = spawn_bonus_apples(width, height, real_targets, forbidden, desired_total=8)

    targets = set(real_targets) | set(apples)
    eaten_at = {}
    for cell in snake:
        if cell in targets:
            targets.remove(cell)
            eaten_at[cell] = 0

    frames = [list(snake)]
    eaten_count = len(eaten_at)

    for step in range(1, max_eat_steps + 1):
        if not targets:
            break

        head = snake[0]
        blocked = set(snake[:-1])
        candidate = bfs_nearest_target(head, targets, blocked, width, height)

        if candidate is not None and len(snake) > 10:
            will_grow = candidate in targets and len(snake) < max_len
            future_body = set([candidate] + (snake if will_grow else snake[:-1]))
            space = flood_fill_count(candidate, future_body - {candidate}, width, height, limit=len(snake))
            if space < min(len(snake) // 2, 12) and len(targets) > 1:
                candidate = None

        if candidate is None:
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
            eaten_count += 1

        if will_eat and len(snake) < max_len:
            snake = [candidate] + snake
        else:
            snake = [candidate] + snake[:-1]

        frames.append(list(snake))

    bonk_target = seek_self_bonk(snake, frames, width, height)
    return frames, eaten_at, apples, bonk_target, eaten_count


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


def build_svg(grid, frames, eaten_at, apples, bonk_target, eaten_count, theme_name):
    theme = THEMES[theme_name]
    height = len(grid)
    width = len(grid[0])
    svg_w = PAD_X * 2 + width * PITCH
    svg_h = PAD_Y * 2 + height * PITCH

    move_frames = len(frames)
    step_dur = max(0.065, min(0.11, 18.0 / max(1, move_frames - 1)))
    t_move = (move_frames - 1) * step_dur
    t_bonk_peak = t_move + 0.09
    t_bonk_recoil = t_move + 0.20
    t_gameover = 3.40
    t_total = t_move + t_gameover

    max_seg = max(len(f) for f in frames)

    # 1. Grid cells (fade to empty color when eaten)
    cell_elements = []
    empty_color = theme["levels"][0]
    for y in range(height):
        for x in range(width):
            lvl = grid[y][x]
            rx = PAD_X + x * PITCH
            ry = PAD_Y + y * PITCH
            base_color = theme["levels"][lvl]
            if (x, y) in eaten_at and lvl > 0:
                t_eat = eaten_at[(x, y)] * step_dur
                kt = format_keytimes([0.0, max(0.001, t_eat), t_total - 0.05, t_total], t_total)
                cell_elements.append(
                    f'  <rect x="{rx}" y="{ry}" width="{CELL}" height="{CELL}" rx="2.5" fill="{base_color}">'
                    f'<animate attributeName="fill" values="{base_color};{empty_color};{empty_color};{base_color}" '
                    f'keyTimes="{kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />'
                    f"</rect>"
                )
            else:
                cell_elements.append(
                    f'  <rect x="{rx}" y="{ry}" width="{CELL}" height="{CELL}" rx="2.5" fill="{base_color}" />'
                )

    # 2. Bonus apples (shown when contributions are 0 or sparse)
    apple_elements = []
    for (ax, ay) in sorted(apples):
        cx, cy = cell_center(ax, ay)
        if (ax, ay) in eaten_at:
            t_eat = eaten_at[(ax, ay)] * step_dur
            kt = format_keytimes([0.0, max(0.001, t_eat), t_total - 0.05, t_total], t_total)
            anim = (
                f'<animate attributeName="opacity" values="1;0;0;1" '
                f'keyTimes="{kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />'
            )
        else:
            anim = ""
        apple_elements.append(
            f'  <g>{anim}'
            f'<circle cx="{cx:.1f}" cy="{cy + 0.6:.1f}" r="4.2" fill="{theme["apple"]}" />'
            f'<ellipse cx="{cx + 1.2:.1f}" cy="{cy - 4.0:.1f}" rx="2.0" ry="1.1" transform="rotate(-25 {cx + 1.2:.1f} {cy - 4.0:.1f})" fill="{theme["apple_leaf"]}" />'
            f"</g>"
        )

    # 3. Solid continuous snake body (<polyline> animated via SMIL points)
    last_frame = frames[-1]
    last_head_xy = cell_center(*last_frame[0])
    bonk_xy = cell_center(*bonk_target)
    lunge_xy = (
        last_head_xy[0] + (bonk_xy[0] - last_head_xy[0]) * 0.42,
        last_head_xy[1] + (bonk_xy[1] - last_head_xy[1]) * 0.42,
    )
    impact_xy = (
        (last_head_xy[0] + bonk_xy[0]) / 2.0,
        (last_head_xy[1] + bonk_xy[1]) / 2.0,
    )

    body_times = [i * step_dur for i in range(move_frames)] + [t_bonk_peak, t_bonk_recoil, t_total]
    body_values = []
    for f in frames:
        coords = [cell_center(x, y) for (x, y) in f]
        body_values.append(polyline_str(coords, max_seg))

    last_coords = [cell_center(x, y) for (x, y) in last_frame]
    lunge_coords = [lunge_xy] + last_coords[1:]
    body_values.append(polyline_str(lunge_coords, max_seg))
    body_values.append(polyline_str(last_coords, max_seg))
    body_values.append(polyline_str(last_coords, max_seg))

    body_kt = format_keytimes(body_times, t_total)
    body_vals_str = ";".join(body_values)

    # 4. Head translation + discrete rotation
    head_pos_vals = [f"{cell_center(*f[0])[0]:.1f} {cell_center(*f[0])[1]:.1f}" for f in frames]
    head_pos_vals.append(f"{lunge_xy[0]:.1f} {lunge_xy[1]:.1f}")
    head_pos_vals.append(f"{last_head_xy[0]:.1f} {last_head_xy[1]:.1f}")
    head_pos_vals.append(f"{last_head_xy[0]:.1f} {last_head_xy[1]:.1f}")

    head_angles = []
    for t, f in enumerate(frames):
        if t + 1 < move_frames:
            head_angles.append(direction_angle(f[0], frames[t + 1][0]))
        else:
            head_angles.append(direction_angle(f[0], bonk_target))

    rot_times = [0.0]
    rot_vals = [str(head_angles[0])]
    for t in range(1, move_frames):
        if head_angles[t] != head_angles[t - 1]:
            rot_times.append(t * step_dur)
            rot_vals.append(str(head_angles[t]))
    rot_times.append(t_total)
    rot_vals.append(rot_vals[-1])
    rot_kt = format_keytimes(rot_times, t_total)

    # 5. Post-bonk snake dissolve
    snake_fade_times = [
        0.0,
        t_bonk_recoil + 0.08,
        t_bonk_recoil + 0.22,
        t_bonk_recoil + 0.36,
        t_bonk_recoil + 0.95,
        t_total - 0.05,
        t_total,
    ]
    snake_fade_vals = "1;1;0.35;0.85;0;0;1"
    snake_fade_kt = format_keytimes(snake_fade_times, t_total)

    # Alive eyes vs X-eyes switch at bonk impact
    eye_kt = format_keytimes([0.0, t_bonk_peak, t_total - 0.05, t_total], t_total)

    # Impact star burst at collision point
    spark_kt = format_keytimes(
        [0.0, t_bonk_peak - 0.01, t_bonk_peak, t_bonk_peak + 0.40, t_bonk_peak + 0.70, t_total],
        t_total,
    )

    # Dissolving Game Over card (blur + opacity dissolve in, hold, dissolve out)
    banner_kt = format_keytimes(
        [0.0, t_bonk_recoil + 0.25, t_bonk_recoil + 0.75, t_total - 0.90, t_total - 0.15, t_total],
        t_total,
    )

    cx_mid = svg_w / 2.0
    cy_mid = svg_h / 2.0
    card_w = 204.0
    card_h = 54.0
    score_label = f"SCORE  {eaten_count}"

    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" role="img" aria-label="Blue growing GitHub contribution snake with dissolving game over animation">',
        "  <defs>",
        '    <filter id="go-dissolve" x="-25%" y="-35%" width="150%" height="170%">',
        '      <feGaussianBlur in="SourceGraphic" stdDeviation="0">',
        f'        <animate attributeName="stdDeviation" values="6;6;0;0;7;7" keyTimes="{banner_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "      </feGaussianBlur>",
        "    </filter>",
        "  </defs>",
        "  <style>",
        "    .tongue { animation: tongue-flicker 0.8s ease-in-out infinite; transform-origin: 6px 0px; }",
        "    @keyframes tongue-flicker { 0%, 60%, 100% { transform: scaleX(0.2); opacity: 0.2; } 72%, 88% { transform: scaleX(1); opacity: 1; } }",
        "    .go-title { font: 700 15px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; letter-spacing: 3px; }",
        "    .go-sub { font: 600 12px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; letter-spacing: 1.5px; }",
        "  </style>",
        "  <g>",
        *cell_elements,
        *apple_elements,
        "  </g>",
        "  <g>",
        f'    <animate attributeName="opacity" values="{snake_fade_vals}" keyTimes="{snake_fade_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'    <polyline fill="none" stroke="{theme["body"]}" stroke-width="10.4" stroke-linecap="round" stroke-linejoin="round" points="{body_values[0]}">',
        f'      <animate attributeName="points" values="{body_vals_str}" keyTimes="{body_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "    </polyline>",
        "    <g>",
        f'      <animateTransform attributeName="transform" type="translate" values="{";".join(head_pos_vals)}" keyTimes="{body_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "      <g>",
        f'        <animateTransform attributeName="transform" type="rotate" values="{";".join(rot_vals)}" keyTimes="{rot_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        "        <g>",
        f'          <animate attributeName="opacity" values="1;0;0;1" keyTimes="{eye_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'          <path class="tongue" d="M 6 0 L 12 0 L 15 -2.2 M 12 0 L 15 2.2" stroke="{theme["tongue"]}" stroke-width="1.35" fill="none" stroke-linecap="round" stroke-linejoin="round" />',
        "        </g>",
        f'        <rect x="-6.0" y="-5.6" width="13.2" height="11.2" rx="4.6" fill="{theme["head"]}" />',
        f'        <rect x="-3.2" y="-2.2" width="5.2" height="4.4" rx="2.0" fill="{theme["head_highlight"]}" opacity="0.35" />',
        "        <g>",
        f'          <animate attributeName="opacity" values="1;0;0;1" keyTimes="{eye_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'          <circle cx="3.2" cy="-2.8" r="1.9" fill="{theme["eye_white"]}" />',
        f'          <circle cx="3.9" cy="-2.8" r="0.95" fill="{theme["eye_pupil"]}" />',
        f'          <circle cx="3.2" cy="2.8" r="1.9" fill="{theme["eye_white"]}" />',
        f'          <circle cx="3.9" cy="2.8" r="0.95" fill="{theme["eye_pupil"]}" />',
        "        </g>",
        '        <g opacity="0">',
        f'          <animate attributeName="opacity" values="0;1;1;0" keyTimes="{eye_kt}" calcMode="discrete" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'          <path d="M 1.8 -4.0 L 4.4 -1.4 M 4.4 -4.0 L 1.8 -1.4 M 1.8 1.4 L 4.4 4.0 M 4.4 1.4 L 1.8 4.0" stroke="{theme["x_eye"]}" stroke-width="1.4" stroke-linecap="round" />',
        "        </g>",
        "      </g>",
        "    </g>",
        "  </g>",
        f'  <g transform="translate({impact_xy[0]:.1f} {impact_xy[1]:.1f})" opacity="0">',
        f'    <animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="{spark_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'    <path d="M 0 -11 L 2.2 -3.2 L 10 -6 L 4.2 0 L 10 6 L 2.2 3.2 L 0 11 L -2.2 3.2 L -10 6 L -4.2 0 L -10 -6 L -2.2 -3.2 Z" fill="{theme["spark"]}" />',
        "  </g>",
        '  <g filter="url(#go-dissolve)" opacity="0">',
        f'    <animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="{banner_kt}" dur="{t_total:.2f}s" repeatCount="indefinite" />',
        f'    <rect x="{cx_mid - card_w / 2:.1f}" y="{cy_mid - card_h / 2:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="12" fill="{theme["banner_bg"]}" fill-opacity="{theme["banner_bg_opacity"]}" stroke="{theme["banner_border"]}" stroke-width="1.25" />',
        f'    <text x="{cx_mid:.1f}" y="{cy_mid - 6:.1f}" text-anchor="middle" fill="{theme["banner_title"]}" class="go-title">GAME OVER</text>',
        f'    <line x1="{cx_mid - 56:.1f}" y1="{cy_mid + 2:.1f}" x2="{cx_mid + 56:.1f}" y2="{cy_mid + 2:.1f}" stroke="{theme["banner_divider"]}" stroke-width="1" />',
        f'    <text x="{cx_mid:.1f}" y="{cy_mid + 18:.1f}" text-anchor="middle" fill="{theme["banner_sub"]}" class="go-sub">{score_label}</text>',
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
    frames, eaten_at, apples, bonk_target, eaten_count = simulate_snake(grid)

    os.makedirs("dist", exist_ok=True)
    light_svg = build_svg(grid, frames, eaten_at, apples, bonk_target, eaten_count, "light")
    dark_svg = build_svg(grid, frames, eaten_at, apples, bonk_target, eaten_count, "dark")

    with open("dist/github-contribution-grid-snake.svg", "w", encoding="utf-8") as f:
        f.write(light_svg)
    with open("dist/github-contribution-grid-snake-dark.svg", "w", encoding="utf-8") as f:
        f.write(dark_svg)

    print(
        f"Generated blue snake SVGs for {username}: {len(frames)} steps, "
        f"{eaten_count} eaten ({len(apples)} bonus apples), max length {max(len(fr) for fr in frames)}."
    )


if __name__ == "__main__":
    main()
