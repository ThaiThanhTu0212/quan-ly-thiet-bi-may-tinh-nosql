import { apiRequest, type Product } from './api';

export type MovementType = 'opening' | 'receipt' | 'adjustment' | 'sale' | 'cancellation';
export interface Movement {
  movement_id: string; sku: string; quantity_delta: number; movement_type: MovementType;
  actor_id: string; reason: string; request_id: string; order_code: string | null; created_at: string;
}
export interface ManualOperation {
  kind: 'receipt' | 'adjustment'; sku: string; amount: number; reason: string; request_id: string;
}
export const movementLabels: Record<MovementType, string> = {
  opening: 'Số dư đầu kỳ', receipt: 'Nhập hàng', adjustment: 'Điều chỉnh', sale: 'Bán hàng', cancellation: 'Hoàn kho',
};
export function submitInventory(operation: ManualOperation) {
  const { sku, amount, reason, request_id, kind } = operation;
  return apiRequest<{ movement: Movement; current_stock: number | null; replayed: boolean }>(
    '/admin/inventory/' + (kind === 'receipt' ? 'receipts' : 'adjustments'), {
      method: 'POST', body: JSON.stringify({ sku, reason, request_id,
        ...(kind === 'receipt' ? { quantity: amount } : { quantity_delta: amount }) }),
    });
}
export function getInventoryHistory(params: { sku?: string; type?: string; from?: string; to?: string; skip: number; limit: number }, signal?: AbortSignal) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => { if (value !== undefined && value !== '') query.set(key, String(value)); });
  return apiRequest<{ items: Movement[]; total: number }>('/admin/inventory/movements?' + query, { signal });
}
export function getInventoryProducts(q: string, skip: number, signal?: AbortSignal) {
  return apiRequest<{ items: Product[]; total: number }>('/admin/products?' + new URLSearchParams({ q, skip: String(skip), limit: '10' }), { signal });
}

export type InventoryAuditStatus = 'matched' | 'mismatch' | 'untracked' | 'invalid';

interface InventoryAuditItem {
  sku: string;
  name: string;
  baseline_at: string | null;
  current_stock: number | null;
  expected_stock: number | null;
  difference: number | null;
  status: InventoryAuditStatus;
}

export interface InventoryAuditResult {
  items: InventoryAuditItem[];
  total: number;
  summary: Record<InventoryAuditStatus, number>;
}

export function getInventoryAudit(
  filters: { sku: string; status: InventoryAuditStatus | ''; skip: number; limit: number },
  signal: AbortSignal,
) {
  const query = new URLSearchParams({ skip: String(filters.skip), limit: String(filters.limit) });
  if (filters.sku) query.set('sku', filters.sku);
  if (filters.status) query.set('status', filters.status);
  return apiRequest<InventoryAuditResult>('/admin/inventory/audit?' + query, { signal });
}

export function isManualOperation(value: unknown): value is ManualOperation {
  if (!value || typeof value !== 'object') return false;
  const v = value as ManualOperation;
  return ['receipt', 'adjustment'].includes(v.kind) && typeof v.sku === 'string' && /^[a-zA-Z0-9_-]{1,64}$/.test(v.sku)
    && Number.isInteger(v.amount) && v.amount !== 0 && Math.abs(v.amount) <= 2147483647 && (v.kind !== 'receipt' || v.amount > 0)
    && typeof v.reason === 'string' && !!v.reason.trim() && v.reason.length <= 500
    && typeof v.request_id === 'string' && /^[a-zA-Z0-9_-]{8,100}$/.test(v.request_id);
}
