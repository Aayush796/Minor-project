"""Offline SVG graph viewer; embeds one base and deltas, never remote assets."""
import json
from pathlib import Path


def export_view(graph_dir, scenario_id, output):
    root = Path(graph_dir)
    base = json.loads((root/'base_graph.json').read_text())
    events = [json.loads(line) for line in (root/scenario_id/'events.jsonl').read_text().splitlines()]
    from .recorder import replay
    replay(root, scenario_id)  # Validate before exposing the replay.
    render(base, events, output)


def export_baseline(base_path, output):
    render(json.loads(Path(base_path).read_text()), [], output)


def render(base, events, output):
    payload = json.dumps(dict(base=base, events=events), allow_nan=False).replace('<', '\\u003c')
    template = Path(__file__).with_name('viewer.html').read_text()
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(template.replace('__DATA__', payload))
