"""Hand-laid-out SVG diagrams for solution design documents (reference copy from the sf-diagrams skill).

Every diagram is plain SVG with explicit coordinates: boxes (object cards with a coloured
header and field rows), arrows (orthogonal paths), numbered badges, labels and zones.
Coordinates are in SVG user units; the HTML scales the drawing to the page width.
"""
import html

e = html.escape
OR = "#ea580c"          # integration arrows
FONT = 'Segoe UI, Inter, -apple-system, Helvetica, Arial, sans-serif'
MONO = 'font-family="ui-monospace,Menlo,Consolas,monospace"'

# kind → (header fill, header text, border). Kinds are semantic; a project may add its own:
#   COL["erp"] = ("#fce7f3", "#9d174d", "#ec4899")
COL = {
    "custom": ("#fef3c7", "#92400e", "#f59e0b"),   # the solution's own custom object (thick border)
    "ind":    ("#1f2937", "#ffffff", "#1f2937"),   # identity / key standard object (dark header)
    "chan":   ("#dbeafe", "#1e3a8a", "#3b82f6"),   # communication consent
    "purp":   ("#d1fae5", "#065f46", "#10b981"),   # purpose & legal basis
    "auth":   ("#ede9fe", "#4c1d95", "#8b5cf6"),   # authorization / participation consent
    "svc":    ("#e2e8f0", "#0f172a", "#475569"),   # new custom component (Apex / Flow)
    "mce":    ("#cffafe", "#155e75", "#06b6d4"),   # Marketing Cloud Engagement
    "az":     ("#e0f2fe", "#075985", "#0284c7"),   # Azure
    "grey":   ("#f3f4f6", "#374151", "#9ca3af"),   # reference to another decision
    "old":    ("#f1f5f9", "#64748b", "#94a3b8"),   # retired / MVP
    # field groups by data classification
    "con":    ("#dbeafe", "#1e3a8a", "#3b82f6"),   # IDN / CON
    "hlt":    ("#fee2e2", "#991b1b", "#ef4444"),   # sensitive / special category
    "ops":    ("#e0e7ff", "#3730a3", "#6366f1"),   # OPS
    "cns":    ("#ede9fe", "#4c1d95", "#8b5cf6"),   # CNS
    "ref":    ("#d1fae5", "#065f46", "#10b981"),   # referral & clinic
    "mkt":    ("#cffafe", "#155e75", "#06b6d4"),   # marketing segmentation
    "tec":    ("#f3f4f6", "#374151", "#9ca3af"),   # TEC
    # process diagrams
    "step":   ("#dbeafe", "#1e3a8a", "#3b82f6"),   # process step / task
    "done":   ("#dcfce7", "#166534", "#16a34a"),   # good end state, consent evidence, aggregates
    "warn":   ("#fee2e2", "#991b1b", "#ef4444"),   # error, escalation, stores health data
    "pii":    ("#fef3c7", "#92400e", "#f59e0b"),   # personal data without health data
    "next":   ("#e0e7ff", "#3730a3", "#6366f1"),   # later phase
    "rej":    ("#fee2e2", "#991b1b", "#ef4444"),   # rejected (dashed)
}
DASHED = {"old", "rej"}
SANS = {"mce", "svc", "az", "grey", "old"}   # field rows in sans-serif (prose), others in monospace (API names)


def box(x, y, w, title, api, kind, fields, hl=(), sans=None):
    """Object card. fields = [(name, note)], hl = indexes of highlighted rows. Height = 46 + 18 × rows.
    sans: force sans-serif rows (prose) or monospace (API names); default depends on kind."""
    bg, fg, stroke = COL[kind]
    sans = (kind in SANS) if sans is None else sans
    h = 46 + 18 * len(fields)
    sw = 2.5 if kind == "custom" else 1.2
    dash = ' stroke-dasharray="6 4"' if kind in DASHED else ''
    o = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#fff" stroke="{stroke}" stroke-width="{sw}"{dash}/>',
         f'<path d="M{x} {y+8} a8 8 0 0 1 8 -8 h{w-16} a8 8 0 0 1 8 8 v26 h{-w} z" fill="{bg}"/>',
         f'<text x="{x+10}" y="{y+16}" font-size="13" font-weight="700" fill="{fg}">{e(title)}</text>']
    af = '' if sans else ' ' + MONO
    o.append(f'<text x="{x+10}" y="{y+29}" font-size="10" fill="{fg}" opacity=".85"{af}>{e(api)}</text>')
    for i, (n, note) in enumerate(fields):
        cy = y + 47 + 18 * i
        if i in hl:
            hc = "#fde68a" if kind == "custom" else "#fed7aa"
            o.append(f'<rect x="{x+4}" y="{cy-9}" width="{w-8}" height="18" rx="3" fill="{hc}"/>')
        ff = ' font-size="11.5"' if sans else ' font-size="11.5" ' + MONO
        o.append(f'<text x="{x+10}" y="{cy+4}"{ff} fill="#111827">{e(n)}</text>')
        if note:
            o.append(f'<text x="{x+w-10}" y="{cy+4}" font-size="10.5" fill="#6b7280" text-anchor="end">{e(note)}</text>')
    return ''.join(o)


def tw(s, size):
    """Rough text width in user units (sans-serif), used to size label backgrounds."""
    w = 0.0
    for ch in s:
        w += 0.66 if ch.isupper() or ch in "MW@%" else 0.3 if ch in "il.,:;|!' " else 0.54
    return w * size


class Diagram:
    """Collects layers (zones, arrows, boxes, labels) and renders one <svg> with unique marker ids."""

    def __init__(self, name, w, h, aria):
        self.p, self.w, self.h, self.aria = name.replace("-", ""), w, h, aria
        self.zones, self.lines, self.boxes, self.labels = [], [], [], []

    # ---- layers
    def zone(self, x, y, w, h, title, fill, stroke, tcolor, tx=None, dash=None, size=12):
        ds = f' stroke-dasharray="{dash}"' if dash else ''
        tx = tx if tx is not None else x + 16
        t = (f'<text x="{tx}" y="{y+26}" font-size="{size}" font-weight="800" letter-spacing=".08em" '
             f'fill="{tcolor}">{e(title)}</text>') if title else ''
        self.zones.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}"{ds}/>{t}')

    def band(self, x, y, w, h, title, kind):
        """Light group background behind boxes of one kind, with a small caption."""
        bg, fg, stroke = COL[kind]
        self.zones.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{bg}" fill-opacity=".35" '
                          f'stroke="{stroke}" stroke-opacity=".35"/>'
                          f'<text x="{x+10}" y="{y+13}" font-size="9.5" font-weight="800" letter-spacing=".08em" '
                          f'fill="{fg if kind != "ind" else "#1f2937"}">{e(title)}</text>')

    def box(self, *a, **k):
        self.boxes.append(box(*a, **k))

    def arrow(self, d, color="#374151", w=1.5, dash=None, head="arr"):
        ds = f' stroke-dasharray="{dash}"' if dash else ''
        me = f' marker-end="url(#{self.p}{head})"' if head else ''
        self.lines.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}"{ds}{me}/>')

    def integ(self, d, head=True, dash=None):
        self.arrow(d, OR, 3, dash, "o" if head else None)

    def writes(self, d):
        self.arrow(d, "#475569", 1.5, "3 3")

    def generic(self, d):
        self.arrow(d, "#64748b", 3, "8 5", "g")

    def badge(self, x, y, n):
        fs = 13 if len(str(n)) == 1 else 10.5
        self.labels.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{OR}"/>'
                           f'<text x="{x}" y="{y+4.5}" font-size="{fs}" font-weight="700" fill="#fff" text-anchor="middle">{n}</text>')

    def nbadge(self, x, y, n):
        """Annotation badge on UI mockups (navy) – orange badges stay reserved for process step numbers."""
        fs = 12 if len(str(n)) == 1 else 10
        self.labels.append(f'<circle cx="{x}" cy="{y}" r="10" fill="#1e293b"/>'
                           f'<text x="{x}" y="{y+4}" font-size="{fs}" font-weight="700" fill="#fff" text-anchor="middle">{n}</text>')

    def label(self, x, y, l1, l2=None, anchor="start", color=OR, sub="#7c2d12"):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ''
        s = f'<text x="{x}" y="{y}" font-size="11.5" font-weight="700" fill="{color}"{a}>{e(l1)}</text>'
        if l2:
            s += f'<text x="{x}" y="{y+14}" font-size="11" fill="{sub}"{a}>{e(l2)}</text>'
        self.labels.append(s)

    def small(self, x, y, t, color="#475569", anchor="start", rotate=False):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ''
        r = f' transform="rotate(-90 {x} {y})"' if rotate else ''
        self.labels.append(f'<text x="{x}" y="{y}" font-size="9.5" fill="{color}" font-weight="600"{a}{r}>{e(t)}</text>')

    def text(self, x, y, t, size=11, color="#334155", weight=400, anchor="start"):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ''
        self.labels.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}"{a}>{e(t)}</text>')

    def legend(self, x, y, items, per_row=6, col_w=None):
        """items: (kind or 'lookup' / 'integ' / 'writes' / 'generic', label)."""
        col_w = col_w or (self.w - 2 * x) / per_row
        out = []
        for i, (k, lab) in enumerate(items):
            cx, cy = x + (i % per_row) * col_w, y + (i // per_row) * 20
            if k == "hl":
                out.append(f'<rect x="{cx}" y="{cy-9}" width="14" height="12" rx="3" fill="#fed7aa"/>')
            elif k in COL:
                bg, fg, stroke = COL[k]
                dash = ' stroke-dasharray="3 2"' if k in DASHED else ''
                out.append(f'<rect x="{cx}" y="{cy-9}" width="14" height="12" rx="3" fill="{bg}" stroke="{stroke}"{dash}/>')
            elif k == "lookup":
                out.append(f'<path d="M{cx} {cy-3} H{cx+16}" stroke="#374151" stroke-width="1.5" marker-end="url(#{self.p}arr)"/>')
            elif k == "integ":
                out.append(f'<path d="M{cx} {cy-3} H{cx+16}" stroke="{OR}" stroke-width="3" marker-end="url(#{self.p}o)"/>')
            elif k == "writes":
                out.append(f'<path d="M{cx} {cy-3} H{cx+16}" stroke="#475569" stroke-width="1.5" stroke-dasharray="3 3" marker-end="url(#{self.p}arr)"/>')
            elif k == "async":
                out.append(f'<path d="M{cx} {cy-3} H{cx+16}" stroke="{OR}" stroke-width="2.5" stroke-dasharray="4 3" marker-end="url(#{self.p}o)"/>')
            elif k == "reply":
                out.append(f'<path d="M{cx} {cy-3} H{cx+16}" stroke="#64748b" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#{self.p}arr)"/>')
            elif k == "badge":
                out.append(f'<circle cx="{cx+7}" cy="{cy-3}" r="7" fill="{OR}"/>')
            elif k == "screen":
                out.append(f'<rect x="{cx}" y="{cy-10}" width="18" height="14" rx="4" fill="#fff" stroke="#0b5cab"/>'
                           f'<text x="{cx+9}" y="{cy+1}" font-size="9.5" font-weight="800" fill="#0b5cab" text-anchor="middle">A</text>')
            elif k == "generic":
                out.append(f'<path d="M{cx} {cy-3} H{cx+16}" stroke="#64748b" stroke-width="3" stroke-dasharray="5 3"/>')
            out.append(f'<text x="{cx+22}" y="{cy+1}" font-size="11" fill="#475569">{e(lab)}</text>')
        self.labels.append(''.join(out))

    # ---- process diagrams: step nodes, decisions, notes
    def node(self, x, y, w, h, title, lines=(), kind="step", mono=False, rx=9):
        """Filled step card, text centred: bold title + up to three short lines."""
        bg, fg, stroke = COL[kind]
        n = len(lines)
        ty = y + h / 2 - (n * 14) / 2 + 4
        ds = ' stroke-dasharray="6 4"' if kind in DASHED else ''
        o = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{bg}" stroke="{stroke}" stroke-width="1.4"{ds}/>',
             f'<text x="{x+w/2}" y="{ty}" font-size="12.5" font-weight="700" fill="{fg}" text-anchor="middle">{e(title)}</text>']
        mf = ' ' + MONO if mono else ''
        for i, t in enumerate(lines):
            o.append(f'<text x="{x+w/2}" y="{ty+15+14*i}" font-size="11" fill="#334155" text-anchor="middle"{mf}>{e(t)}</text>')
        self.boxes.append(''.join(o))

    def start(self, x, y):
        """Initial pseudo-state of a state diagram."""
        self.boxes.append(f'<circle cx="{x}" cy="{y}" r="9" fill="#1f2937"/>')

    def diamond(self, cx, cy, w, h, title, kind="grey"):
        bg, fg, stroke = COL[kind]
        self.boxes.append(f'<path d="M{cx} {cy-h/2} L{cx+w/2} {cy} L{cx} {cy+h/2} L{cx-w/2} {cy} z" fill="{bg}" '
                          f'stroke="{stroke}" stroke-width="1.4"/>'
                          f'<text x="{cx}" y="{cy+4.5}" font-size="12.5" font-weight="700" fill="{fg}" text-anchor="middle">{e(title)}</text>')

    def tag(self, x, y, l1, l2=None, anchor="start", color="#334155", sub="#64748b"):
        """Edge label on a white background so it stays readable over lines."""
        wd = max(tw(l1, 11), tw(l2, 10.5) if l2 else 0) + 8
        bx = x - 4 if anchor == "start" else x - wd / 2 if anchor == "middle" else x - wd + 4
        hh = 30 if l2 else 16
        a = f' text-anchor="{anchor}"' if anchor != "start" else ''
        s = (f'<rect x="{bx:.1f}" y="{y-12}" width="{wd:.1f}" height="{hh}" rx="3" fill="#fff" fill-opacity=".92"/>'
             f'<text x="{x}" y="{y}" font-size="11" font-weight="600" fill="{color}"{a}>{e(l1)}</text>')
        if l2:
            s += f'<text x="{x}" y="{y+14}" font-size="10.5" fill="{sub}"{a}>{e(l2)}</text>'
        self.labels.append(s)

    def note(self, x, y, w, lines, kind="pii"):
        bg, fg, stroke = COL[kind]
        h = 14 + 16 * len(lines)
        o = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{bg}" fill-opacity=".6" stroke="{stroke}"/>']
        for i, t in enumerate(lines):
            o.append(f'<text x="{x+12}" y="{y+20+16*i}" font-size="11.5" fill="#334155">{e(t)}</text>')
        self.labels.append(''.join(o))

    # ---- sequence diagrams: lanes, lifelines, numbered messages, alt frames
    def lanes(self, lanes, y, y_end, w=150, h=44):
        """lanes: [(x_centre, title, sub, kind)]. Draws the head cards and dashed lifelines."""
        for x, title, sub, kind in lanes:
            self.zones.append(f'<path d="M{x} {y+h} V{y_end}" stroke="#94a3b8" stroke-width="1.3" stroke-dasharray="5 4"/>')
            self.node(x - w / 2, y, w, h, title, [sub] if sub else [], kind)

    def frame(self, x, y, w, h, tag, cond):
        self.zones.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#f8fafc" fill-opacity=".55" '
                          f'stroke="#64748b" stroke-width="1.2"/>'
                          f'<path d="M{x} {y+6} a6 6 0 0 1 6 -6 H{x+40} V{y+12} L{x+32} {y+20} H{x} z" fill="#e2e8f0" stroke="#64748b" stroke-width="1"/>'
                          f'<text x="{x+8}" y="{y+14}" font-size="10.5" font-weight="800" fill="#334155">{e(tag)}</text>'
                          f'<text x="{x+50}" y="{y+14}" font-size="11" font-style="italic" fill="#475569">[{e(cond)}]</text>')

    def split(self, x, y, w, cond):
        self.zones.append(f'<path d="M{x} {y} H{x+w}" stroke="#64748b" stroke-width="1.1" stroke-dasharray="6 4"/>'
                          f'<text x="{x+50}" y="{y+15}" font-size="11" font-style="italic" fill="#475569">[{e(cond)}]</text>')

    def msg(self, x1, x2, y, n, l1, l2=None, style="call", side="right"):
        """Numbered message between lifelines (badge on the sender). style: call | integ | async | reply.
        x1 == x2 draws a self-call; side places its loop and label right or left of the lifeline."""
        col, wd, dash, head = {"call": ("#374151", 1.5, None, "arr"), "integ": (OR, 3, None, "o"),
                               "async": (OR, 2.5, "7 4", "o"), "reply": ("#64748b", 1.5, "4 3", "arr")}[style]
        if x1 == x2:
            sg = 1 if side == "right" else -1
            self.arrow(f"M{x1+12*sg} {y} H{x1+40*sg} V{y+16} H{x1+3*sg}", col, wd, dash, head)
            self.tag(x1 + 48 * sg, y + 4, l1, l2, "start" if sg > 0 else "end")
        else:
            sg = 1 if x2 > x1 else -1
            self.arrow(f"M{x1+12*sg} {y} H{x2-3*sg}", col, wd, dash, head)
            mid = (x1 + x2) / 2 + 6 * sg
            self.tag(mid, y - 7, l1, None, "middle")
            if l2:
                self.tag(mid, y + 16, l2, None, "middle", "#64748b")
        self.badge(x1, y, n)

    # ---- output
    def svg(self):
        p = self.p
        defs = (f'<defs>'
                f'<marker id="{p}arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#374151"/></marker>'
                f'<marker id="{p}o" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{OR}"/></marker>'
                f'<marker id="{p}g" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#64748b"/></marker>'
                f'<marker id="{p}c" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="#0891b2"/></marker>'
                f'</defs>')
        body = ''.join(self.zones + self.lines + self.boxes + self.labels)
        return (f'<svg viewBox="0 0 {self.w} {self.h}" xmlns="http://www.w3.org/2000/svg" role="img" '
                f'aria-label="{e(self.aria)}" font-family="{FONT}">{defs}{body}</svg>\n')
