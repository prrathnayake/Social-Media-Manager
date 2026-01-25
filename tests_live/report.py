"""
HTML Report Generator for Live E2E Tests

Generates a visual report from scenario run results.
"""
import os
import json
from datetime import datetime
from typing import Dict, List


HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Live E2E Report: {scenario_id}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 40px; background: #1a1a2e; color: #eee; }}
        h1 {{ color: #00d4ff; }}
        .pass {{ color: #00ff88; }}
        .fail {{ color: #ff4444; }}
        .card {{ background: #16213e; padding: 20px; border-radius: 8px; margin: 20px 0; }}
        .metric {{ display: inline-block; margin-right: 30px; }}
        .metric-value {{ font-size: 24px; font-weight: bold; color: #00d4ff; }}
        .metric-label {{ font-size: 12px; color: #888; }}
        .timeline {{ margin: 20px 0; }}
        .event {{ padding: 10px; margin: 5px 0; border-left: 3px solid #00d4ff; background: #0f3460; }}
        .event-time {{ color: #888; font-size: 12px; }}
        .event-type {{ font-weight: bold; color: #00d4ff; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #333; }}
        th {{ background: #0f3460; }}
        .badge {{ padding: 4px 8px; border-radius: 4px; font-size: 12px; }}
        .badge-pass {{ background: #00ff8820; color: #00ff88; }}
        .badge-fail {{ background: #ff444420; color: #ff4444; }}
        img {{ max-width: 200px; border-radius: 8px; margin: 5px; }}
    </style>
</head>
<body>
    <h1>🧪 {scenario_id}</h1>
    <p>Run ID: <code>{run_id}</code> | {timestamp}</p>
    
    <div class="card">
        <h2 class="{status_class}">{status_emoji} {status_text}</h2>
        <div class="metrics">
            <div class="metric">
                <div class="metric-value">{llm_calls}</div>
                <div class="metric-label">LLM Calls</div>
            </div>
            <div class="metric">
                <div class="metric-value">{tool_calls}</div>
                <div class="metric-label">Tool Calls</div>
            </div>
            <div class="metric">
                <div class="metric-value">{clarifications}</div>
                <div class="metric-label">Clarifications</div>
            </div>
            <div class="metric">
                <div class="metric-value">{tokens_total}</div>
                <div class="metric-label">Tokens</div>
            </div>
        </div>
    </div>
    
    {failures_section}
    
    <div class="card">
        <h2>📊 Expectations</h2>
        <table>
            <tr><th>Check</th><th>Expected</th><th>Actual</th><th>Status</th></tr>
            {expectations_rows}
        </table>
    </div>
    
    <div class="card">
        <h2>📜 Event Timeline</h2>
        <div class="timeline">
            {timeline_events}
        </div>
    </div>
    
    {images_section}
</body>
</html>
"""


def generate_html_report(report_dir: str) -> str:
    """Generate HTML report from a scenario run."""
    summary_path = os.path.join(report_dir, "summary.json")
    trace_path = os.path.join(report_dir, "trace.jsonl")
    
    if not os.path.exists(summary_path):
        return ""
    
    with open(summary_path, "r") as f:
        summary = json.load(f)
    
    # Load trace events
    events = []
    if os.path.exists(trace_path):
        with open(trace_path, "r") as f:
            for line in f:
                if line.strip():
                    events.append(json.loads(line))
    
    # Build expectations table
    expectations_rows = ""
    for exp in summary.get("expectations_met", []):
        status_badge = '<span class="badge badge-pass">✓</span>' if exp.get("passed") else '<span class="badge badge-fail">✗</span>'
        expectations_rows += f"<tr><td>{exp['key']}</td><td>{exp['expected']}</td><td>{exp['actual']}</td><td>{status_badge}</td></tr>\n"
    
    # Build timeline
    timeline_events = ""
    for event in events:
        event_type = event.get("event_type", "unknown")
        timestamp = event.get("timestamp", "")[:19]
        data_preview = str(event.get("data", {}))[:100]
        timeline_events += f'<div class="event"><span class="event-time">{timestamp}</span> <span class="event-type">{event_type}</span><br>{data_preview}</div>\n'
    
    # Failures section
    failures_section = ""
    if summary.get("failures"):
        failures_html = "<br>".join(summary["failures"])
        failures_section = f'<div class="card"><h2 class="fail">❌ Failures</h2><p>{failures_html}</p></div>'
    
    # Images section (placeholder)
    images_section = ""
    images_dir = os.path.join(report_dir, "images")
    if os.path.exists(images_dir):
        images_html = ""
        for img in os.listdir(images_dir):
            images_html += f'<img src="images/{img}" alt="{img}">'
        if images_html:
            images_section = f'<div class="card"><h2>🖼️ Generated Images</h2>{images_html}</div>'
    
    # Metrics
    metrics = summary.get("metrics", {})
    
    html = HTML_TEMPLATE.format(
        scenario_id=summary.get("scenario_id", "Unknown"),
        run_id=summary.get("run_id", ""),
        timestamp=summary.get("timestamp", "")[:19],
        status_class="pass" if summary.get("passed") else "fail",
        status_emoji="✅" if summary.get("passed") else "❌",
        status_text="PASSED" if summary.get("passed") else "FAILED",
        llm_calls=metrics.get("llm_calls", 0),
        tool_calls=metrics.get("tool_calls", 0),
        clarifications=metrics.get("clarifications", 0),
        tokens_total=metrics.get("tokens_in", 0) + metrics.get("tokens_out", 0),
        failures_section=failures_section,
        expectations_rows=expectations_rows or "<tr><td colspan='4'>No expectations checked</td></tr>",
        timeline_events=timeline_events or "<p>No events recorded</p>",
        images_section=images_section
    )
    
    # Write HTML
    html_path = os.path.join(report_dir, "report.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    
    return html_path


def generate_index_report(reports_dir: str) -> str:
    """Generate index HTML with all runs."""
    index_path = os.path.join(reports_dir, "live_index.jsonl")
    if not os.path.exists(index_path):
        return ""
    
    runs = []
    with open(index_path, "r") as f:
        for line in f:
            if line.strip():
                runs.append(json.loads(line))
    
    rows = ""
    for run in reversed(runs[-50:]):  # Last 50
        status = "✅" if run.get("pass") else "❌"
        rows += f"""<tr>
            <td>{status}</td>
            <td>{run.get('scenario', '')}</td>
            <td>{run.get('run_id', '')}</td>
            <td>{run.get('llm_calls', 0)}</td>
            <td>{run.get('tool_calls', 0)}</td>
            <td>{run.get('clarifications', 0)}</td>
            <td>{run.get('timestamp', '')[:16]}</td>
        </tr>"""
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <title>Live E2E Test Index</title>
    <style>
        body {{ font-family: -apple-system, sans-serif; margin: 40px; background: #1a1a2e; color: #eee; }}
        h1 {{ color: #00d4ff; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ padding: 10px; text-align: left; border-bottom: 1px solid #333; }}
        th {{ background: #0f3460; }}
    </style>
</head>
<body>
    <h1>🧪 Live E2E Test Index</h1>
    <table>
        <tr><th>Status</th><th>Scenario</th><th>Run ID</th><th>LLM</th><th>Tools</th><th>Clarify</th><th>Time</th></tr>
        {rows}
    </table>
</body>
</html>"""
    
    out_path = os.path.join(reports_dir, "index.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    
    return out_path
