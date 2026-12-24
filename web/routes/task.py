"""Background task routes: list, log, live stream, cancel."""

import json

from flask import Blueprint, jsonify, request

bp = Blueprint("task", __name__)


@bp.route("/api/tasks")
def api_tasks():
    """List all known tasks and their status."""
    from web.core import tasks

    result = []
    for tid, task in tasks.items():
        result.append(
            {
                "id": tid,
                "status": task.status,
            }
        )
    return jsonify(result)


@bp.route("/api/task/<task_id>")
def api_task(task_id):
    """Task status and log, without consuming the SSE stream.

    Query params:
        since: index of the first log line wanted (default 0)
        limit: most lines returned; older ones are dropped (default 200)
        wait:  seconds to hold the request while the task runs (max 25)
    """
    import time

    from web.core import tasks

    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404

    since = max(0, request.args.get("since", 0, type=int))
    limit = min(max(1, request.args.get("limit", 200, type=int)), 1000)
    wait = min(max(0, request.args.get("wait", 0, type=int)), 25)

    deadline = time.monotonic() + wait
    while task.status == "running" and time.monotonic() < deadline:
        time.sleep(0.25)

    status = task.status
    end = len(task.log)
    start = max(since, end - limit)
    return jsonify(
        {
            "id": task_id,
            "status": status,
            "lines": task.log[start:end],
            "skipped": max(0, start - since),
            "next": end,
        }
    )


@bp.route("/api/task/<task_id>/cancel", methods=["POST"])
def api_task_cancel(task_id):
    from web.core import tasks

    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    if task.status != "running":
        return jsonify({"error": "Task not running"}), 400
    task.cancel()
    return jsonify({"ok": True})


@bp.route("/api/stream/<task_id>")
def api_stream(task_id):
    import queue as queue_mod

    from flask import Response, stream_with_context

    from web.core import tasks

    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404

    def generate():
        while True:
            try:
                data = task.q.get(timeout=30)
                yield f"data: {data}\n\n"
                parsed = json.loads(data)
                if parsed.get("level") == "done":
                    break
            except queue_mod.Empty:
                yield "data: {}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
