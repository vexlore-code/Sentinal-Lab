"""Generate the current project architecture as SVG and editable Excalidraw.

Run from the repository root:
    python3 docs/architecture/render_architecture.py

The optional PNG export requires a local Chromium-compatible browser:
    python3 docs/architecture/render_architecture.py --browser /path/to/chrome

Only Python's standard library is required for vector generation. This script
documents the implementation; it never reads secrets or changes application data.
"""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import subprocess
import tempfile


WIDTH, HEIGHT = 2400, 1990
OUT = Path(__file__).resolve().parent
INK = "#183344"
MUTED = "#526877"
LINE = "#647d8d"
TEAL = "#087c80"
BLUE = "#275da0"
AMBER = "#996015"
RED = "#a43f43"


class Diagram:
    def __init__(self):
        self.items = []

    def add(self, kind, x, y, width, height, *, layer=2, **values):
        item = dict(
            id=f"architecture-{len(self.items) + 1}",
            kind=kind, x=x, y=y, width=width, height=height, layer=layer,
            **values,
        )
        self.items.append(item)
        return item["id"]

    def rect(self, x, y, width, height, fill="#ffffff", stroke="#cfdae1", *, layer=2, dashed=False):
        return self.add("rectangle", x, y, width, height, fill=fill, stroke=stroke, layer=layer, dashed=dashed)

    def text(self, x, y, text, size=22, color=INK, *, bold=False, width=600, layer=3):
        return self.add("text", x, y, width, len(text.splitlines()) * size * 1.4,
                        text=text, size=size, color=color, bold=bold, layer=layer)

    def arrow(self, points, color=LINE, *, dashed=False, head=True):
        xs, ys = zip(*points)
        return self.add("arrow", min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys),
                        points=points, color=color, dashed=dashed, head=head, layer=1)

    def panel(self, x, y, width, height, number, title, subtitle):
        self.rect(x, y, width, height, fill="#f3f6f8", stroke="#dce4e9", layer=0)
        self.text(x+24, y+20, number, 22, TEAL, bold=True, width=50)
        self.text(x+80, y+16, title, 28, bold=True, width=width-110)
        self.text(x+24, y+56, subtitle, 20, MUTED, width=width-48)

    def card(self, x, y, width, height, title, body, *, fill="#ffffff", accent=INK, dashed=False, size=22):
        shape = self.rect(x, y, width, height, fill=fill, stroke=accent if dashed else "#cad8df", dashed=dashed)
        self.text(x+20, y+16, title, 25, accent, bold=True, width=width-40)
        self.text(x+20, y+58, body, size, MUTED, width=width-40)
        return shape

    def write(self):
        ordered = sorted(self.items, key=lambda item: item["layer"])
        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title description">',
            '<title id="title">Sentinal-Lab: current project architecture</title>',
            '<desc id="description">React and the Vite proxy call FastAPI, which composes fixture and YAML adapters, the R1 to R6 domain core, SQLite persistence, a simulated cluster, and a clock. Optional nginx, Prometheus, and Grafana are distinguished with dashed outlines. Console tracing and Git history are implemented. Advisory Reasoning supports rules, Claude, local and fault adapters with validated fallback; MiraiAPI analysis is live-verified for A/F/Q; Ollama is not live-verified. GitRemediation produces dry-run proposals without GitHub or cluster writes. The lower strip describes the human-supervised recovery lifecycle.</desc>',
            '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="context-stroke"/></marker></defs>',
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>',
        ]
        scene = []
        for index, item in enumerate(ordered):
            kind = item["kind"]
            base = dict(
                id=item["id"], type=kind, x=item["x"], y=item["y"],
                width=item["width"], height=item["height"], angle=0,
                strokeColor=item.get("stroke", item.get("color", INK)),
                backgroundColor=item.get("fill", "transparent"), fillStyle="solid",
                strokeWidth=2, strokeStyle="dashed" if item.get("dashed") else "solid",
                roughness=0, opacity=100, groupIds=[], frameId=None,
                roundness=None, seed=1000+index, version=1, versionNonce=0,
                isDeleted=False, boundElements=None, updated=0, link=None, locked=False,
            )
            dash = ' stroke-dasharray="9 7"' if item.get("dashed") else ""
            if kind == "rectangle":
                svg.append(f'<rect x="{item["x"]}" y="{item["y"]}" width="{item["width"]}" height="{item["height"]}" rx="12" fill="{item["fill"]}" stroke="{item["stroke"]}" stroke-width="2"{dash}/>')
            elif kind == "text":
                size = item["size"]
                lines = item["text"].splitlines()
                weight = 700 if item["bold"] else 400
                svg.append(f'<text x="{item["x"]}" y="{item["y"]}" fill="{item["color"]}" font-family="Arial, Helvetica, sans-serif" font-size="{size}" font-weight="{weight}" dominant-baseline="text-before-edge">')
                for line_index, line in enumerate(lines):
                    svg.append(f'<tspan x="{item["x"]}" y="{item["y"]+line_index*size*1.4}">{html.escape(line)}</tspan>')
                svg.append('</text>')
                base.update(text=item["text"], originalText=item["text"], fontSize=size,
                            fontFamily=2, textAlign="left", verticalAlign="top", baseline=size,
                            containerId=None, lineHeight=1.4)
            elif kind == "arrow":
                points = " ".join(f"{x},{y}" for x, y in item["points"])
                marker = ' marker-end="url(#arrow)"' if item["head"] else ""
                svg.append(f'<polyline points="{points}" fill="none" stroke="{item["color"]}" stroke-width="2.5" stroke-linejoin="round"{dash}{marker}/>')
                base.update(points=[[x-item["x"], y-item["y"]] for x, y in item["points"]],
                            lastCommittedPoint=None, startBinding=None, endBinding=None,
                            startArrowhead=None, endArrowhead="arrow" if item["head"] else None)
            scene.append(base)
        svg.append('</svg>')
        svg_path = OUT / "project-architecture.svg"
        svg_path.write_text("\n".join(svg)+"\n", encoding="utf-8")
        excalidraw_path = OUT / "project-architecture.excalidraw"
        excalidraw_path.write_text(json.dumps({
            "type": "excalidraw", "version": 2, "source": "Sentinal-Lab architecture generator",
            "elements": scene, "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None},
            "files": {},
        }, indent=2)+"\n", encoding="utf-8")
        print(f"Wrote {svg_path.name} and {excalidraw_path.name} ({len(scene)} elements).")
        return svg_path


def architecture():
    d = Diagram()
    d.text(56, 35, "Sentinal-Lab", 48, bold=True, width=850)
    d.text(56, 96, "CHA-BAGAN Ops AI  /  Current project architecture", 26, MUTED, width=1200)
    d.text(1820, 52, "CODE-BASED VIEW", 20, TEAL, bold=True, width=500)
    d.text(1820, 88, "A–H + Q/R · 5 Dec 2026", 21, MUTED, width=540)
    d.arrow([(58, 156), (114, 156)], TEAL)
    d.text(130, 140, "Implemented call / data flow", 21, MUTED, width=400)
    d.rect(555, 141, 48, 28, fill="#fff9ed", stroke=AMBER, dashed=True)
    d.text(618, 140, "Optional service or deployment", 21, MUTED, width=450)
    d.rect(1115, 141, 48, 28, fill="#fff1f1", stroke=RED, dashed=True)
    d.text(1178, 140, "Planned / not live-verified", 21, MUTED, width=450)
    d.text(1810, 140, "Recovery effects are simulated", 21, TEAL, bold=True, width=510)

    # Containers are always behind connectors and nodes.
    d.panel(56, 200, 2288, 350, "01", "Interface & HTTP", "Browser requests /api/*; Vite removes the prefix before forwarding to the API.")
    d.panel(56, 590, 2288, 620, "02", "Analysis, policy & recovery", "FastAPI composes adapters and calls the domain; the core has no FastAPI, SQLite, YAML, or LLM dependency.")
    d.panel(56, 1250, 1400, 390, "03", "Platform visibility", "Available API instrumentation, plus optional separately installed services.")
    d.panel(1496, 1250, 848, 390, "04", "Advisory reasoning", "Validated analysis/PIR; rules retain decision authority.")
    d.panel(56, 1680, 2288, 250, "05", "Human-supervised incident lifecycle", "Protected writes require approval; failed verification can escalate instead of closing.")

    # Interface.
    d.card(80, 295, 240, 215, "Operator", "Select scenario\nInspect evidence\nApprove / reject\nVerify / close", fill="#eef7f7", accent=TEAL, size=21)
    d.card(360, 295, 520, 215, "React dashboard · :5173", "Dashboard · incidents · service map\nSLO / budgets · evidence explorer\nRemediation · audit · Agent activity\nFetch client + useResource", accent=BLUE, size=22)
    d.card(920, 295, 520, 215, "Vite development proxy", "/api/* → localhost:8000/*\nJSON GET + POST requests\nSession storage: execution keys\nLocal storage: theme preference", accent=BLUE, size=22)
    d.card(1480, 295, 840, 215, "FastAPI composition root · backend/api/main.py", "Analysis routes: /scenarios/* · /config/slo\nWorkflow: /incidents/* · /demo/reset\nPlatform: /health · /platform/status · /metrics\nValidation · serialization · error handling · telemetry", accent=TEAL, size=22)
    for start, end in [(320, 360), (880, 920), (1440, 1480)]:
        d.arrow([(start, 400), (end, 400)], TEAL)
    d.arrow([(1900, 510), (1900, 570), (1190, 570), (1190, 700)], TEAL)
    d.text(1260, 548, "Load adapters → analyze / call IncidentService", 19, TEAL, width=620)

    # Core, inputs, and adapter boundaries.
    d.rect(80, 700, 530, 470, fill="#edf3fa", stroke="#cad8e9")
    d.text(104, 718, "INPUT ADAPTERS", 23, BLUE, bold=True, width=480)
    d.card(104, 770, 482, 145, "Corrected fixture repository", "Corrected A–H; opt-in Q/R\nRequests + quoted telemetry\nDerived Q snapshot; R fault replay", size=20)
    d.card(104, 930, 482, 145, "YAML configuration loaders", "config/slo.yaml · attribution.yaml\nagent.yaml · evidence.yaml · ignored .env\nPolicy + backend-only credentials", size=20)
    d.text(104, 1092, "CLI → same SLI / attribution modules\npython -m backend.cli all", 19, BLUE, width=482)

    d.rect(690, 700, 1000, 470, fill="#edf7f5", stroke="#bcdad3")
    d.text(714, 718, "DOMAIN CORE · backend/core/", 23, TEAL, bold=True, width=900)
    d.card(714, 790, 290, 130, "R1 · Observe", "Exclusions + SLI\nBudget + burn tiers", accent=TEAL, size=21)
    d.card(1034, 790, 290, 130, "R2 · Attribute", "Evidence + candidates\nCause / missing data", accent=TEAL, size=21)
    d.card(1354, 790, 312, 130, "R3 · Impact", "Routes + severity\nRetry amplification", accent=TEAL, size=21)
    d.arrow([(586, 835), (714, 835)], BLUE)
    d.arrow([(1004, 855), (1034, 855)], TEAL)
    d.arrow([(1324, 855), (1354, 855)], TEAL)
    d.arrow([(586, 1010), (714, 1010)], BLUE)
    d.card(714, 970, 610, 165, "R4–R6 · IncidentService + lifecycle", "Ordered plan → guards → human decision\nIdempotent execute → verify → human close\nHold / refuse / escalate + audit every step", accent=TEAL, size=22)
    d.card(1354, 970, 312, 190, "Pure ports", "FixtureRepository\nAuditStore + unit of work\nRemediation · Clock\nReasoning\nGitRemediation", accent=TEAL, size=18)
    d.arrow([(1510, 920), (1510, 945), (1018, 945), (1018, 970)], TEAL)
    d.arrow([(1324, 1050), (1354, 1050)], TEAL)

    d.rect(1760, 700, 560, 470, fill="#f5f1e9", stroke="#ddd2bd")
    d.text(1784, 718, "RUNTIME ADAPTERS", 23, AMBER, bold=True, width=500)
    d.card(1784, 770, 512, 155, "SQLiteStore · demo.db", "backend/data/demo.db\nincidents · audit · execution keys\nsimulated values · analyses · settings", accent=AMBER, size=21)
    d.card(1784, 955, 512, 105, "SimulatedCluster", "Apply / undo / observe via SQLite tx", accent=AMBER, size=21)
    d.card(1784, 1090, 512, 65, "SystemClock · UTC audit timestamps", "", accent=AMBER, size=20)
    d.arrow([(1666, 1050), (1730, 1050), (1730, 845), (1784, 845)], AMBER)
    d.arrow([(1730, 1015), (1784, 1015)], AMBER)
    d.arrow([(1730, 1050), (1730, 1122), (1784, 1122)], AMBER)
    d.arrow([(2040, 955), (2040, 925)], AMBER)

    # Observability: arrow direction is the actual query direction.
    d.card(80, 1345, 420, 250, "API instrumentation", "/metrics: request count + latency\n/platform/status: DB aggregates\nIncident / SLO gauges refresh\nwhen platform status is read\nTracing: per-request OTel spans", accent=BLUE, size=20)
    d.card(550, 1345, 390, 105, "Prometheus · :9090", "Scrapes :8000/metrics every 5s", fill="#fff9ed", accent=AMBER, dashed=True, size=20)
    d.card(1010, 1345, 420, 105, "Grafana", "Provisioned datasource + dashboard", fill="#fff9ed", accent=AMBER, dashed=True, size=20)
    d.arrow([(550, 1400), (500, 1400)], AMBER, dashed=True)
    d.arrow([(1010, 1400), (940, 1400)], AMBER, dashed=True)
    d.card(550, 1490, 390, 105, "Console trace exporter", "Local spans; no OTLP collector", accent=BLUE, size=20)
    d.arrow([(500, 1540), (550, 1540)], BLUE)
    d.card(1010, 1490, 420, 130, "Git history + dry-run revert", "config Git history: read-only\nGitRemediation → DryRunGitRemediation\nDraft only; no GitHub / push / patch", accent=BLUE, size=17)

    d.rect(1520, 1345, 800, 250, fill="#eef7f7", stroke=TEAL)
    d.text(1540, 1362, "Advisory analysis and PIR", 25, TEAL, bold=True, width=750)
    d.text(1540, 1406, "Reasoning → rules / Claude SDK / Ollama / fault\nClaude: optional MiraiAPI; official API by default\nStrict JSON + known evidence / claim checks", 19, TEAL, width=750)
    d.text(1540, 1500, "MiraiAPI A/F/Q live-verified; Ollama not live-verified\n20s default / 45s local deadline; safe fallback\nCorrection · adapter swap · kill switch · autonomy", 18, MUTED, width=750)

    d.text(80, 1649, "Planned: Collector + telemetry query ports, separate worker/outbox and real Git PR opener. No production mesh is connected.", 18, MUTED, width=2250)

    # Workflow is descriptive, not a separate automatic agent loop.
    steps = [
        ("R1 · Observe", "Compute indicator"),
        ("R2 · Attribute", "Correlate evidence"),
        ("R3 · Impact", "Scope + severity"),
        ("R4 · Plan", "Safety + approval"),
        ("R5 · Execute", "Simulated write"),
        ("R6 · Verify + close", "Two checks + human close"),
    ]
    for index, (title, body) in enumerate(steps):
        x = 80 + index*374
        d.card(x, 1780, 344, 100, title, body, fill="#ffffff", accent=TEAL, size=20)
        if index < len(steps)-1:
            d.arrow([(x+344, 1830), (x+374, 1830)], TEAL)
    d.text(80, 1893, "Human-recency · emergency · controller ownership · idempotency · blast radius  |  Audit + replay keys persist across restarts", 20, MUTED, width=2250)
    d.text(56, 1952, "Deployment: single Uvicorn :8000, or optional nginx :8000 → Uvicorn :8001 + :8002 sharing SQLite.  |  Agent activity enabled; models advisory only; no live cluster writes.", 20, MUTED, width=2290)
    return d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, help="Chromium-compatible executable for PNG export")
    args = parser.parse_args()
    svg_path = architecture().write()
    if args.browser:
        png_path = OUT / "project-architecture.png"
        with tempfile.TemporaryDirectory(prefix="sentinal-architecture-browser-") as profile:
            subprocess.run([
                str(args.browser.resolve()), "--headless", "--no-sandbox", "--disable-gpu",
                "--disable-dev-shm-usage", "--hide-scrollbars", "--no-first-run",
                f"--user-data-dir={profile}", f"--window-size={WIDTH},{HEIGHT}",
                "--force-device-scale-factor=1", f"--screenshot={png_path}", svg_path.as_uri(),
            ], check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        print(f"Wrote {png_path.name}.")


if __name__ == "__main__":
    main()
