# Wait and monitor jobs

Durable jobs stay on the worker or workstation device. The API only waits or subscribes.

## Wait

`POST /api/v1/tasks/{id}/wait?timeout=30`

Blocks the caller until `completed`, `failed`, `cancelled`, `expired`, or `dead_letter`, or until timeout (max 120s). The response includes `wait.timed_out`.

Use wait when the next step cannot start until the job finishes.

## Monitor

Creating a task returns `id` immediately. `GET /api/v1/tasks/{id}` is the snapshot. `GET /api/v1/tasks/{id}/events?timeout=60` is an SSE stream of status changes.

Use monitor when the main flow should continue while another agent watches a long script, computer-use session, or model download.
