"""Generate docs/brahma-loop.svg for the README.

Usage: python docs/make_loop_svg.py docs

A lotus mandala in the natural-dye palette of Kalamkari textiles: six petals for the six modes around
brahma at the centre, each petal leading to its steps. Colors follow three token layers
(primitive pigments -> semantic roles -> component parts).
"""
import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(sys.argv[1])

# ---- primitive tokens: Kalamkari natural dyes on cotton
PIGMENT = {
    'cotton': '#F4EAD5', 'cotton-deep': '#E9DBBE', 'iron-black': '#2B211B', 'sepia': '#6E5B4A',
    'gold': '#B08A3E', 'indigo': '#2F4A7A', 'myrobalan': '#5B6B2F', 'turmeric': '#C28A14',
    'madder': '#A8322A', 'peacock': '#1E6B6B', 'kattha': '#8A4B2A',
}
P = PIGMENT

# ---- semantic tokens: roles
SEMANTIC = {'ground': P['cotton'], 'ground-deep': P['cotton-deep'], 'ink': P['iron-black'], 'ink-muted': P['sepia'],
              'gilt': P['gold'], 'on-dye': P['cotton'], 'center': P['iron-black'], 'center-name': P['cotton'],
            'modes': [P['indigo'], P['myrobalan'], P['turmeric'], P['madder'], P['peacock'], P['kattha']]}


# ---- component tokens
def component(s):
    return {
        'panel': s['ground'], 'border': s['gilt'], 'border-dots': s['gilt'], 'corner': s['gilt'],
        'title': s['gilt'],
        'ring': s['gilt'], 'ring-dots': s['gilt'], 'inner-petal': s['gilt'], 'petal-numeral': s['on-dye'],
        'center-bg': s['center'], 'center-name': s['center-name'], 'center-dots': s['gilt'],
        'flow': s['ink-muted'], 'flow-return': s['gilt'], 'leader': s['ink-muted'],
        'mode-name': s['ink'], 'tagline': s['ink-muted'], 'step': s['ink'],
        'you-bg': s['ink'], 'you-fg': s['ground'], 'legend': s['ink-muted'], 'modes': s['modes'],
    }


# (name, alias, tagline, steps, output, loops)
# step: (kind, title, detail); kinds: A an agent, M several agents, C a check without a model, Y your decision
# loops: (from step, back to step), both 0-based
MODES = [
    ('research', '/sanjaya', 'settle the decision before you design', [
        ('A', 'Frame the decision', 'problem, scope, scale, timeline, options'),
        ('Y', 'Approve options and cruxes', 'do nothing and reuse come first'),
        ('M', 'Search papers, the web and repos', 'scholarly APIs, the web, GitHub, PyPI'),
        ('Y', "Approve each round's reads", 'one batch per round, public pages only'),
        ('M', 'Read every related page', 'papers and PDFs, docs, code, advisories'),
        ('A', 'Settle the decision', 'stop when no answer could change it'),
    ], 'research.md', [(5, 2)]),
    ('plan', '/drishti', 'turn an idea into checks you approved', [
        ('A', 'A scout maps the code', 'more under deep, three in change mode'),
        ('Y', 'Interview rounds', 'until nothing is guessed'),
        ('A', 'Blind critic', 'attacks the draft without your context'),
        ('Y', 'Settle every design choice', 'options with a recommendation'),
        ('A', 'Analyze gate', 'conflicts, gaps and stale claims'),
        ('Y', 'Approve each milestone', 'the plan is accepted one part at a time'),
    ], 'requirements.md · plan.md', []),
    ('build', '/nirmana', 'one reviewed step at a time', [
        ('A', 'Failing test first', 'then the smallest change that passes'),
        ('A', 'Lint and self-review', 'lint script, then a read of the diff'),
        ('A', 'Independent reviewer', 'did not write it · a fail redoes the step'),
        ('Y', 'Your check-in', 'continue, change or stop · then next step'),
        ('M', 'Judges grade every check', 'met, partial, missing or contradicted'),
        ('A', 'Converge', 'what the plan promised but is missing'),
    ], 'branch + living spec', [(2, 0), (3, 0)]),
    ('review', '/vetala', 'only findings that survive proof', [
        ('C', 'Scope and pin the commits', 'dimensions, preset and a secret scan'),
        ('M', 'Finders and hunters', '12 dimensions · 4 attack areas'),
        ('A', 'Merge duplicates', 'agreement becomes confidence'),
        ('A', 'Quote-check every finding', 'a stronger model re-locates a miss'),
        ('M', 'Skeptics', 'prove it with a command or a quote'),
        ('A', 'Arbiter', 'rules only on split verdicts'),
    ], 'report + review page', []),
    ('fix', '/sanjivani', 'your call on every finding', [
        ('Y', 'Pick a fix for each finding', 'a fix, an alternative, or don’t fix'),
        ('C', 'Remember every no', 'look-alikes are never raised again'),
        ('A', 'Writers apply your picks', 'with a regression test'),
        ('C', 'Lint the result', 'changed files only'),
        ('A', 'Update the report and page', 'a status on every finding'),
    ], 'fixes in your working tree', []),
    ('learn', '/medha', 'gets better with every run', [
        ('A', 'Capture a lesson', 'offered at the end of every run'),
        ('A', 'Make it reproducible', 'a command, a test or a note'),
        ('A', 'Stage a fix to brahma', 'a baseline copy and a proposed copy'),
        ('C', 'Evaluate it', 'fails before, passes after, held-out pass'),
        ('Y', 'Approve the exact diff', 'nothing changes without you'),
    ], 'every mode improves', []),
]
NUMERALS = '123456'
ANGLES = [-120, -60, 0, 60, 120, 180]          # clockwise from upper left
BLOCK_W = 312
ROWS = (44, 422, 800)
BLOCKS = [(40, ROWS[0]), (848, ROWS[0]), (848, ROWS[1]), (848, ROWS[2]), (40, ROWS[2]), (40, ROWS[1])]
LEADER_Y = [350, 350, 180, 22, 22, 180]      # where each leader meets its block, from the block top
STEP_PITCH = 44
DOCS = 'https://github.com/DarshanBhansali/brahma/blob/main/docs/steps.md'

W, H = 1200, 1220
CX, CY = 600, 605
SERIF = "'Iowan Old Style', 'Palatino Linotype', Palatino, 'Book Antiqua', Georgia, serif"
SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def polar(r, deg):
    t = math.radians(deg)
    return CX + r * math.cos(t), CY + r * math.sin(t)


def f(p):
    return f'{p[0]:.1f} {p[1]:.1f}'


def text(x, y, s, size, fill, weight=400, anchor='start', family=SANS, extra='', maxw=None):
    m = f' data-max="{maxw}"' if maxw else ''
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{m} {extra}>{escape(s)}</text>')


def link(anchor, label, body):
    url = f'{DOCS}#{anchor}'
    return f'<a href="{url}" xlink:href="{url}" target="_top"><title>{escape(label)}</title>{body}</a>'


def petal(a, r0, r1, half, fill, opacity=1.0):
    bl, br, tip = polar(r0, a - half), polar(r0, a + half), polar(r1, a)
    c1, c2 = polar(r0 + (r1 - r0) * 0.55, a - half * 1.3), polar(r1 - (r1 - r0) * 0.22, a - half * 0.45)
    c3, c4 = polar(r1 - (r1 - r0) * 0.22, a + half * 0.45), polar(r0 + (r1 - r0) * 0.55, a + half * 1.3)
    op = f' fill-opacity="{opacity}"' if opacity < 1 else ''
    return (f'<path d="M{f(bl)} C{f(c1)} {f(c2)} {f(tip)} C{f(c3)} {f(c4)} {f(br)} '
            f'A{r0} {r0} 0 0 0 {f(bl)} Z" fill="{fill}"{op}/>')


def arrowhead(p, deg, color, size=8):
    """Triangle at p pointing along the clockwise tangent at angle deg."""
    t = math.radians(deg)
    dx, dy = -math.sin(t), math.cos(t)
    nx, ny = -dy, dx
    back = (p[0] - dx * size, p[1] - dy * size)
    pts = [p, (back[0] + nx * size * 0.55, back[1] + ny * size * 0.55), (back[0] - nx * size * 0.55, back[1] - ny * size * 0.55)]
    return '<polygon points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in pts) + f'" fill="{color}"/>'


def tri(x, y, direction, color, size=5):
    d = {'down': [(x, y + size * 0.6), (x - size * 0.6, y - size * 0.4), (x + size * 0.6, y - size * 0.4)],
         'right': [(x + size * 0.6, y), (x - size * 0.4, y - size * 0.6), (x - size * 0.4, y + size * 0.6)]}[direction]
    return '<polygon points="' + ' '.join(f'{a:.1f},{b:.1f}' for a, b in d) + f'" fill="{color}"/>'


def flower(x, y, color, r=6):
    out = [f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r * 0.42:.1f}" fill="{color}" transform="rotate({d} {x} {y})"/>'
           for d in (0, 45, 90, 135)]
    return ''.join(out) + f'<circle cx="{x}" cy="{y}" r="{r * 0.35:.1f}" fill="{color}"/>'


def border(c):
    out = [f'<rect x="8" y="8" width="{W - 16}" height="{H - 16}" rx="18" fill="{c["panel"]}"/>',
           f'<rect x="18" y="18" width="{W - 36}" height="{H - 36}" rx="12" fill="none" stroke="{c["border"]}" stroke-width="1.2"/>',
           f'<rect x="30" y="30" width="{W - 60}" height="{H - 60}" rx="8" fill="none" stroke="{c["border"]}" stroke-width="0.6"/>']
    step = 13
    for x in range(48, W - 40, step):
        out.append(f'<circle cx="{x}" cy="24" r="1.3" fill="{c["border-dots"]}"/><circle cx="{x}" cy="{H - 24}" r="1.3" fill="{c["border-dots"]}"/>')
    for y in range(48, H - 40, step):
        out.append(f'<circle cx="24" cy="{y}" r="1.3" fill="{c["border-dots"]}"/><circle cx="{W - 24}" cy="{y}" r="1.3" fill="{c["border-dots"]}"/>')
    for x, y in ((24, 24), (W - 24, 24), (24, H - 24), (W - 24, H - 24)):
        out.append(flower(x, y, c['corner'], 7))
    return '\n'.join(out)


def mandala(c):
    out = []
    out.append(f'<circle cx="{CX}" cy="{CY}" r="204" fill="none" stroke="{c["ring"]}" stroke-width="1"/>')
    for k in range(72):
        x, y = polar(212, k * 5)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.7" fill="{c["ring-dots"]}"/>')
    out.append(f'<circle cx="{CX}" cy="{CY}" r="220" fill="none" stroke="{c["ring"]}" stroke-width="0.6"/>')
    for a in ANGLES:                                    # the inner layer of the lotus
        out.append(petal(a + 30, 84, 152, 14, c['inner-petal'], 0.38))
    for i, (a, color) in enumerate(zip(ANGLES, c['modes'])):
        x, y = polar(138, a)
        body = petal(a, 84, 192, 20, color) + text(x, y + 9, NUMERALS[i], 26, c['petal-numeral'], 700, 'middle', SERIF)
        out.append(link(MODES[i][0], f'{MODES[i][0]}: details', body))
    out.append(f'<circle cx="{CX}" cy="{CY}" r="76" fill="{c["center-bg"]}" stroke="{c["ring"]}" stroke-width="1.5"/>')
    for k in range(24):
        x, y = polar(67, k * 15)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.4" fill="{c["center-dots"]}"/>')
    out.append(text(CX, CY + 9, 'brahma', 27, c['center-name'], 400, 'middle', SERIF, 'font-style="italic"'))
    for i, a in enumerate(ANGLES):                      # the flow, clockwise between petals
        a2 = ANGLES[(i + 1) % 6] + (360 if i == 5 else 0)
        s, e = a + 11, a2 - 11
        p1, p2 = polar(240, s), polar(240, e)
        back = i == 5
        color = c['flow-return'] if back else c['flow']
        dash = ' stroke-dasharray="4 5"' if back else ''
        out.append(f'<path d="M{f(p1)} A240 240 0 0 1 {f(p2)}" fill="none" stroke="{color}" stroke-width="1.6"{dash}/>')
        out.append(arrowhead(p2, e, color))
    return '\n'.join(out)


def marker(kind, cx, cy, color, c):
    if kind == 'A':
        return f'<circle cx="{cx}" cy="{cy}" r="4" fill="{color}"/>'
    if kind == 'M':
        return (f'<circle cx="{cx}" cy="{cy}" r="8" fill="{c["panel"]}"/>'
                + ''.join(f'<circle cx="{cx + dx}" cy="{cy + dy}" r="2.6" fill="{color}"/>'
                          for dx, dy in ((-4.5, 2.8), (4.5, 2.8), (0, -4.6))))
    if kind == 'C':
        return (f'<path d="M{cx} {cy - 5.5} L{cx + 5.5} {cy} L{cx} {cy + 5.5} L{cx - 5.5} {cy} Z" fill="{c["panel"]}" '
                f'stroke="{color}" stroke-width="1.5"/>')
    if kind == 'Y':
        return (f'<rect x="{cx - 13}" y="{cy - 7}" width="26" height="14" rx="7" fill="{c["you-bg"]}"/>'
                + text(cx, cy + 3.2, 'YOU', 8, c['you-fg'], 700, 'middle', SANS))
    raise ValueError(kind)


def block(i, mode, c):
    name, alias, tagline, steps, output, loops = mode
    color = c['modes'][i]
    x, y = BLOCKS[i]
    head = (text(x, y + 30, name, 28, color, 700, family=SERIF)
            + text(x + BLOCK_W, y + 30, alias, 13.5, color, 600, 'end', MONO))
    out = [link(name, f'{name}: details', head)]
    out.append(text(x, y + 54, tagline, 14, c['tagline'], family=SERIF, extra='font-style="italic"', maxw=BLOCK_W))
    out.append(f'<line x1="{x}" y1="{y + 68}" x2="{x + BLOCK_W}" y2="{y + 68}" stroke="{color}" stroke-width="0.8" '
               f'stroke-dasharray="1 4" stroke-linecap="round"/>')
    mx = x + 24                                         # marker column
    tx = x + 46                                         # text column
    base = [y + 96 + k * STEP_PITCH for k in range(len(steps))]
    centers = [b - 4.5 for b in base]
    out.append(f'<line x1="{mx}" y1="{centers[0]}" x2="{mx}" y2="{centers[-1]}" stroke="{color}" stroke-width="1.2" '
               f'stroke-opacity="0.55"/>')
    for k in range(len(steps) - 1):                     # what comes next
        out.append(tri(mx, (centers[k] + centers[k + 1]) / 2 + 2, 'down', color, 6))
    for n, (src, dst) in enumerate(loops):              # steps that repeat
        lx = x + 8 - n * 5
        y1, y2 = centers[src], centers[dst]
        out.append(f'<path d="M{mx - 9} {y1} H{lx + 5} a5 5 0 0 1 -5 -5 V{y2 + 5} a5 5 0 0 1 5 -5 H{mx - 11}" '
                   f'fill="none" stroke="{color}" stroke-width="1.3"/>')
        out.append(tri(mx - 10, y2, 'right', color, 6))
    for k, (kind, title_, detail) in enumerate(steps):
        b, cy = base[k], centers[k]
        hit = f'<rect x="{x}" y="{b - 17}" width="{BLOCK_W}" height="{STEP_PITCH - 4}" fill="#000" fill-opacity="0"/>'
        body = (hit + marker(kind, mx, cy, color, c)
                + text(tx, b, title_, 14, c['step'], 600, maxw=BLOCK_W - 46)
                + text(tx, b + 17, detail, 12.5, c['tagline'], maxw=BLOCK_W - 46))
        out.append(link(f'{name}-{k + 1}', f'{title_}: details', body))
    oy = y + 96 + 5 * STEP_PITCH + 44
    out.append(text(x + 16, oy, '↳', 15, color, 700))
    out.append(text(tx, oy, output, 13.5, color, 600, family=MONO, maxw=BLOCK_W - 46))
    return '\n'.join(out)


def leaders(c):
    out = []
    for i, a in enumerate(ANGLES):
        bx, by = BLOCKS[i]
        start = polar(226, a)
        right_side = bx > CX
        end = (bx - 12 if right_side else bx + BLOCK_W + 12, by + LEADER_Y[i])
        mid = ((start[0] + end[0]) / 2, end[1])
        out.append(f'<path d="M{f(start)} Q{f(mid)} {f(end)}" fill="none" stroke="{c["leader"]}" stroke-width="1.1" '
                   f'stroke-dasharray="1 4" stroke-linecap="round"/>')
        out.append(f'<circle cx="{end[0]:.1f}" cy="{end[1]:.1f}" r="2.6" fill="{c["modes"][i]}"/>')
    return '\n'.join(out)


def title(c):
    lines = ['Six modes, used in order or one at a time.',
             'Work is checked by agents that did not do it,',
             'and nothing moves on without your decision.',
             'Click a step for the details.']
    out = [text(CX, 112, 'the brahma loop', 30, c['title'], 400, 'middle', SERIF, 'font-style="italic"'),
           ''.join(f'<circle cx="{CX + d}" cy="134" r="1.5" fill="{c["title"]}"/>' for d in range(-40, 41, 10))]
    for k, line in enumerate(lines):
        out.append(text(CX, 176 + k * 23, line, 15, c['tagline'], 400, 'middle', SERIF, maxw=420))
    return '\n'.join(out)


def legend(c):
    ink = c['legend']
    rows = [
        [('A', 'an agent'), ('M', 'several agents')],
        [('C', 'a check, no model'), ('Y', 'your decision')],
        [('N', 'then the next step'), ('U', 'repeats until it passes')],
        [('O', 'what you get'), ('L', 'lessons feed every mode')],
    ]
    out = []
    for r, row in enumerate(rows):
        y = 930 + r * 30
        for k, (kind, label) in enumerate(row):
            x = 418 + k * 190
            if kind == 'O':
                out.append(text(x - 6, y + 5, '↳', 15, ink, 700))
            elif kind == 'L':
                out.append(f'<path d="M{x - 10} {y + 2} q10 -12 20 0" fill="none" stroke="{c["flow-return"]}" '
                           f'stroke-width="1.6" stroke-dasharray="3 3"/>')
            elif kind == 'N':
                out.append(f'<line x1="{x}" y1="{y - 9}" x2="{x}" y2="{y + 9}" stroke="{ink}" stroke-width="1.2"/>'
                           + tri(x, y + 2, 'down', ink, 6))
            elif kind == 'U':
                out.append(f'<path d="M{x + 6} {y + 7} H{x - 4} a4 4 0 0 1 -4 -4 V{y - 3} a4 4 0 0 1 4 -4 H{x + 3}" '
                           f'fill="none" stroke="{ink}" stroke-width="1.3"/>' + tri(x + 5, y - 7, 'right', ink, 6))
            else:
                out.append(marker(kind, x, y, ink, c))
            out.append(text(x + 22, y + 5, label, 14, ink, extra='font-style="italic"', family=SERIF))
    return '\n'.join(out)


def main():
    c = component(SEMANTIC)
    body = [border(c), title(c), leaders(c), mandala(c)] + [block(i, m, c) for i, m in enumerate(MODES)] + [legend(c)]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" '
           f'height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">\n'
           f'<title id="title">The brahma loop</title>\n'
           f'<desc id="desc">A lotus with six petals around brahma: research, plan, build, review, fix and learn, '
           f'each leading to its steps in order, who does them, and what it produces. Each step links to its '
           f'details in docs/steps.md.</desc>\n' + '\n'.join(body) + '\n</svg>\n')
    path = OUT / 'brahma-loop.svg'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding='utf-8', newline='\n')
    print(path, len(svg))


if __name__ == '__main__':
    main()
