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
            kind=kind,
            x=x,
            y=y,
            width=width,
            height=height,
            layer=layer,
            **values,
        )
        self.items.append(item)
        return item["id"]

    def rect(
        self,
        x,
        y,
        width,
        height,
        fill="#ffffff",
        stroke="#cfdae1",
        *,
        layer=2,
        dashed=False,
    ):
        return self.add(
            "rectangle",
            x,
            y,
            width,
            height,
            fill=fill,
            stroke=stroke,
            layer=layer,
            dashed=dashed,
        )

    def text(self, x, y, text, size=22, color=INK, *, bold=False, width=600, layer=3):
        return self.add(
            "text",
            x,
            y,
            width,
            len(text.splitlines()) * size * 1.4,
            text=text,
            size=size,
            color=color,
            bold=bold,
            layer=layer,
        )

    def arrow(self, points, color=LINE, *, dashed=False, head=True):
        xs, ys = zip(*points)
        return self.add(
            "arrow",
            min(xs),
            min(ys),
            max(xs) - min(xs),
            max(ys) - min(ys),
            points=points,
            color=color,
            dashed=dashed,
            head=head,
            layer=1,
        )

    def panel(self, x, y, width, height, number, title, subtitle):
        self.rect(x, y, width, height, fill="#f3f6f8", stroke="#dce4e9", layer=0)
        self.text(x + 24, y + 20, number, 22, TEAL, bold=True, width=50)
        self.text(x + 80, y + 16, title, 28, bold=True, width=width - 110)
        self.text(x + 24, y + 56, subtitle, 20, MUTED, width=width - 48)

    def card(
        self,
        x,
        y,
        width,
        height,
        title,
        body,
        *,
        fill="#ffffff",
        accent=INK,
        dashed=False,
        size=22,
    ):
        shape = self.rect(
            x,
            y,
            width,
            height,
            fill=fill,
            stroke=accent if dashed else "#cad8df",
            dashed=dashed,
        )
        self.text(x + 20, y + 16, title, 25, accent, bold=True, width=width - 40)
        self.text(x + 20, y + 58, body, size, MUTED, width=width - 40)
        return shape

    def write(self):
        ordered = sorted(self.items, key=lambda item: item["layer"])
        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title description">',
            '<title id="title">Sentinal-Lab: current project architecture</title>',
            '<desc id="description">React and Vite call two FastAPI instances through nginx. Domain policy is independent of infrastructure. A separate worker dispatches durable jobs and a bounded agent loop. SQLite stores projections, event history, effects, outboxes and corrections. Collector sends real telemetry to Prometheus, Loki and Tempo. Reasoning and Git adapters have explicit human and guardrail boundaries. Cluster effects are simulated.</desc>',
            '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="context-stroke"/></marker></defs>',
            f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>',
        ]
        scene = []
        for index, item in enumerate(ordered):
            kind = item["kind"]
            base = dict(
                id=item["id"],
                type=kind,
                x=item["x"],
                y=item["y"],
                width=item["width"],
                height=item["height"],
                angle=0,
                strokeColor=item.get("stroke", item.get("color", INK)),
                backgroundColor=item.get("fill", "transparent"),
                fillStyle="solid",
                strokeWidth=2,
                strokeStyle="dashed" if item.get("dashed") else "solid",
                roughness=0,
                opacity=100,
                groupIds=[],
                frameId=None,
                roundness=None,
                seed=1000 + index,
                version=1,
                versionNonce=0,
                isDeleted=False,
                boundElements=None,
                updated=0,
                link=None,
                locked=False,
            )
            dash = ' stroke-dasharray="9 7"' if item.get("dashed") else ""
            if kind == "rectangle":
                svg.append(
                    f'<rect x="{item["x"]}" y="{item["y"]}" width="{item["width"]}" height="{item["height"]}" rx="12" fill="{item["fill"]}" stroke="{item["stroke"]}" stroke-width="2"{dash}/>'
                )
            elif kind == "text":
                size = item["size"]
                lines = item["text"].splitlines()
                weight = 700 if item["bold"] else 400
                svg.append(
                    f'<text x="{item["x"]}" y="{item["y"]}" fill="{item["color"]}" font-family="Arial, Helvetica, sans-serif" font-size="{size}" font-weight="{weight}" dominant-baseline="text-before-edge">'
                )
                for line_index, line in enumerate(lines):
                    svg.append(
                        f'<tspan x="{item["x"]}" y="{item["y"]+line_index*size*1.4}">{html.escape(line)}</tspan>'
                    )
                svg.append("</text>")
                base.update(
                    text=item["text"],
                    originalText=item["text"],
                    fontSize=size,
                    fontFamily=2,
                    textAlign="left",
                    verticalAlign="top",
                    baseline=size,
                    containerId=None,
                    lineHeight=1.4,
                )
            elif kind == "arrow":
                points = " ".join(f"{x},{y}" for x, y in item["points"])
                marker = ' marker-end="url(#arrow)"' if item["head"] else ""
                svg.append(
                    f'<polyline points="{points}" fill="none" stroke="{item["color"]}" stroke-width="2.5" stroke-linejoin="round"{dash}{marker}/>'
                )
                base.update(
                    points=[[x - item["x"], y - item["y"]] for x, y in item["points"]],
                    lastCommittedPoint=None,
                    startBinding=None,
                    endBinding=None,
                    startArrowhead=None,
                    endArrowhead="arrow" if item["head"] else None,
                )
            scene.append(base)
        svg.append("</svg>")
        svg_path = OUT / "project-architecture.svg"
        svg_path.write_text("\n".join(svg) + "\n", encoding="utf-8")
        excalidraw_path = OUT / "project-architecture.excalidraw"
        excalidraw_path.write_text(
            json.dumps(
                {
                    "type": "excalidraw",
                    "version": 2,
                    "source": "Sentinal-Lab architecture generator",
                    "elements": scene,
                    "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None},
                    "files": {},
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(
            f"Wrote {svg_path.name} and {excalidraw_path.name} ({len(scene)} elements)."
        )
        return svg_path


def architecture():
    d = Diagram()
    d.text(56, 35, "Sentinal-Lab", 48, bold=True, width=900)
    d.text(56, 96, "CHA-BAGAN Ops AI / full local runtime", 26, MUTED, width=1300)
    d.text(1760, 58, "5 December 2026", 24, TEAL, bold=True, width=550)
    d.text(
        56,
        150,
        "Solid: implemented path. Amber: configured external boundary. Cluster effects remain simulated.",
        23,
        MUTED,
        width=2260,
    )
    d.panel(
        56,
        200,
        2288,
        320,
        "01",
        "Human interface and API replicas",
        "Vite forwards /api to nginx; both API processes share the same durable store.",
    )
    d.card(
        80,
        300,
        300,
        170,
        "Operator",
        "Inspect / correct / approve\nTake over / kill switch\nRecord human closure",
        accent=TEAL,
        size=21,
    )
    d.card(
        420,
        300,
        450,
        170,
        "React + Vite :5173",
        "Baseline and advanced workspace\nAgent / Git recovery / audit\nPlatform health and data source",
        accent=BLUE,
        size=21,
    )
    d.card(
        910,
        300,
        440,
        170,
        "nginx :8000",
        "Round-robin / upstream failover\nLiveness / dependency readiness\nNo unrelated process cleanup",
        accent=TEAL,
        size=21,
    )
    d.card(
        1390,
        300,
        930,
        170,
        "FastAPI :8001 + :8002",
        "Incident commands and human decisions / bounded model proposals\nAdvanced analysis / telemetry queries / Git Saga phases\nReadiness / platform metrics / review / shared configuration",
        accent=TEAL,
        size=22,
    )
    for start, end in [(380, 420), (870, 910), (1350, 1390)]:
        d.arrow([(start, 385), (end, 385)], TEAL)
    d.panel(
        56,
        560,
        2288,
        640,
        "02",
        "Hexagonal domain and separate worker",
        "Core imports no framework, database, HTTP, model SDK or telemetry client. Adapters own all infrastructure.",
    )
    d.card(
        80,
        680,
        440,
        200,
        "Input adapters",
        "Corrected A-H / advanced I-Q\nMetrics / logs / spans / changes\nFixture + live query strategies\nNormalized attributes and IDs",
        accent=BLUE,
        size=21,
    )
    d.card(
        560,
        680,
        520,
        200,
        "Observe / attribute / impact",
        "Counter resets and unknown gaps\nOccurrences / timeslices / 4 tiers\nMerchant and latency objectives\nMechanism ranking / explicit gaps",
        accent=TEAL,
        size=21,
    )
    d.card(
        1120,
        680,
        520,
        200,
        "IncidentService + State",
        "Plan and ordered safety chain\nExact approval / idempotency\nSeparate cause and symptom checks\nHuman closure / escalation",
        accent=TEAL,
        size=21,
    )
    d.card(
        1680,
        680,
        640,
        200,
        "Bounded agent loop",
        "Observe → model plan → tool → reflect\nL0-L3 / typed tools / trajectory / budgets\nApproval pauses / takeover / kill switch\nIndependent background bulkhead",
        accent=TEAL,
        size=21,
    )
    d.card(
        80,
        930,
        440,
        210,
        "YAML + runtime settings",
        "slo / attribution / agent / advanced\nObjectives and guard specifications\nShared audited adapter selection\nClock and local change-feed ports",
        accent=BLUE,
        size=21,
    )
    d.card(
        560,
        930,
        520,
        210,
        "SQLite / Event stream / CQRS",
        "Incidents / effects / execution keys\nAtomic action + notification outboxes\nAgent state / trajectory / corrections\nRebuild into a new database",
        accent=AMBER,
        size=21,
    )
    d.card(
        1120,
        930,
        520,
        210,
        "Separate worker process",
        "Leased dispatch / retry budget\nCrash replay applies effect once\nHeartbeat / durable notifications\nAgent steps do not block dispatch",
        accent=TEAL,
        size=21,
    )
    d.card(
        1680,
        930,
        640,
        210,
        "Reasoning boundary",
        "Rules / Claude / Ollama / raw fault adapter\nSchema, evidence and scope validation\nConcurrency / timeout / circuit breaker\nPIR fallback; degraded plans held",
        accent=AMBER,
        size=21,
    )
    for start, end in [(520, 560), (1080, 1120), (1640, 1680)]:
        d.arrow([(start, 780), (end, 780)], TEAL)
    d.arrow([(820, 880), (820, 930)], AMBER)
    d.arrow([(1080, 1035), (1120, 1035)], TEAL)
    d.arrow([(2000, 880), (2000, 930)], AMBER)
    d.arrow([(1380, 930), (1380, 880)], TEAL)
    d.panel(
        56,
        1240,
        1410,
        370,
        "03",
        "Real telemetry pipeline",
        "OTLP + Prometheus receivers; resource, transform, tail sampling, batch and memory limits.",
    )
    d.card(
        80,
        1340,
        400,
        225,
        "Collector :14318",
        "Fixture signal replay + app signals\nTrace / metric / log exporters\nLabelled read-only fallback\nDurable replay acceptance ledger",
        accent=BLUE,
        size=20,
    )
    d.card(
        520,
        1340,
        920,
        225,
        "Prometheus / Loki / Tempo",
        "Prometheus :19090 → counter and exemplar queries\nLoki :13100 → scenario-scoped LogQL + trace/request IDs\nTempo :13200 → TraceQL discovery + trace retrieval\nBounded queries / explicit failed joins / sampler gaps\nHTTP, stage, worker, tool, model spans + audit logs",
        accent=BLUE,
        size=21,
    )
    d.arrow([(480, 1450), (520, 1450)], BLUE)
    d.panel(
        1506,
        1240,
        838,
        370,
        "04",
        "Git-native Saga",
        "Local Git is real; local CI/sync/cluster effects are explicitly simulated.",
    )
    d.card(
        1530,
        1340,
        790,
        225,
        "Prepare → approve → CI → sync → verify",
        "Isolated field-level commit / preconditions / exact diff\nConfigured GitHub draft PR + Argo CD adapter boundary\nSync windows / owner guard / Flux interval prediction\nCompensation / uncertain-outcome reconciliation\nSync proof cannot substitute for recovery verification",
        accent=AMBER,
        size=21,
    )
    d.panel(
        56,
        1660,
        2288,
        270,
        "05",
        "Controlled end-to-end workflow",
        "An unavailable model or backend cannot authorize a write. Closure stays a human act.",
    )
    steps = [
        ("Observe + correlate", "Find evidence by scoped query"),
        ("Attribute + impact", "Name fields or request review"),
        ("Plan + guardrails", "Bound tool, scope and budget"),
        ("Human approval", "Confirm exact arguments"),
        ("Worker + verify", "Effect once; check recovery"),
        ("Human closure", "Record verified budget cost"),
    ]
    for index, (title, body) in enumerate(steps):
        x = 80 + index * 374
        d.card(x, 1770, 344, 110, title, body, accent=TEAL, size=18)
        if index < 5:
            d.arrow([(x + 344, 1825), (x + 374, 1825)], TEAL)
    d.text(
        80,
        1894,
        "Emergency and human recency / controller ownership / sync window / idempotency / blast radius / autonomy / approval",
        20,
        MUTED,
        width=2240,
    )
    d.text(
        56,
        1952,
        "Run: bash run.sh --full --model <installed Ollama model> | Local Git demo stays under ignored backend/data/gitops/; problem/ is read-only.",
        20,
        MUTED,
        width=2290,
    )
    return d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--browser", type=Path, help="Chromium-compatible executable for PNG export"
    )
    args = parser.parse_args()
    svg_path = architecture().write()
    if args.browser:
        png_path = OUT / "project-architecture.png"
        with tempfile.TemporaryDirectory(
            prefix="sentinal-architecture-browser-"
        ) as profile:
            subprocess.run(
                [
                    str(args.browser.resolve()),
                    "--headless",
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                    "--hide-scrollbars",
                    "--no-first-run",
                    f"--user-data-dir={profile}",
                    f"--window-size={WIDTH},{HEIGHT}",
                    "--force-device-scale-factor=1",
                    f"--screenshot={png_path}",
                    svg_path.as_uri(),
                ],
                check=True,
                timeout=60,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        print(f"Wrote {png_path.name}.")


if __name__ == "__main__":
    main()
