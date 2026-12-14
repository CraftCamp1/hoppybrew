/**
 * A batch's tasks and its schedule.
 *
 * Internal to `composables/useBatches`, which is the public face of these
 * modules and re-exports what callers use. This folder is not auto-imported
 * by Nuxt (only the top level of `composables/` is).
 */

import type { BatchScheduleItem, BatchTask, BatchTaskCreate, BatchTaskUpdate } from './types'

export function batchTaskRequests(api: ReturnType<typeof useApi>) {
  // ── Tasks ────────────────────────────────────────────────────────────────────

  async function fetchTasks(batchId: string | number): Promise<BatchTask[]> {
    const response = await api.get<BatchTask[]>(`/batches/${batchId}/tasks`)
    return response.data.value ?? []
  }

  // All batches' tasks in ONE request (keyed by batch id), instead of firing
  // one request per batch. The per-batch fan-out (e.g. the calendar page)
  // could flood the backend DB pool and deadlock it.
  async function fetchAllTasks(): Promise<Record<string, BatchTask[]>> {
    const response = await api.get<Record<string, BatchTask[]>>(`/batch-tasks`)
    return response.data.value ?? {}
  }

  async function createTask(batchId: string | number, data: BatchTaskCreate): Promise<BatchTask | null> {
    const response = await api.post<BatchTask>(`/batches/${batchId}/tasks`, data)
    return response.data.value ?? null
  }

  async function updateTask(batchId: string | number, taskId: number, data: BatchTaskUpdate): Promise<BatchTask | null> {
    const response = await api.patch<BatchTask>(`/batches/${batchId}/tasks/${taskId}`, data)
    return response.data.value ?? null
  }

  async function deleteTask(batchId: string | number, taskId: number): Promise<void> {
    await api.delete(`/batches/${batchId}/tasks/${taskId}`)
  }

  async function reorderTasks(batchId: string | number, orderedIds: number[]): Promise<BatchTask[]> {
    const response = await api.put<BatchTask[]>(`/batches/${batchId}/tasks/reorder`, { ordered_ids: orderedIds })
    return response.data.value ?? []
  }

  // ── Schedule ─────────────────────────────────────────────────────────────────

  async function fetchSchedule(batchId: string | number): Promise<BatchScheduleItem[]> {
    const response = await api.get<BatchScheduleItem[]>(`/batches/${batchId}/schedule`)
    return response.data.value ?? []
  }

  async function saveSchedule(batchId: string | number, items: BatchScheduleItem[]): Promise<BatchScheduleItem[]> {
    const response = await api.put<BatchScheduleItem[]>(`/batches/${batchId}/schedule`, items)
    return response.data.value ?? []
  }

  return {
    fetchTasks,
    fetchAllTasks,
    createTask,
    updateTask,
    deleteTask,
    reorderTasks,
    fetchSchedule,
    saveSchedule,
  }
}
