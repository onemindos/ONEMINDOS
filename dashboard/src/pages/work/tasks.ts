// SPDX-License-Identifier: Apache-2.0
import type { OneMind, operations } from '@onemind/sdk';

export type Task = operations['work.task_get']['responses'][200]['content']['application/json'];

export function completeWorkTask(client: OneMind, task: Task) {
  return client.call<Task>({
    method: 'PATCH', path: `/v1/work/projects/${encodeURIComponent(task.project_id)}/tasks/${encodeURIComponent(task.id)}`,
    body: { status: 'done' }, headers: { 'If-Match': String(task.revision) },
  });
}
