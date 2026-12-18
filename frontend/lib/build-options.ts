import type { BuildRecommendation, Product } from './api';
import { buildSlots } from './build-slots';

export type BuildSlot = typeof buildSlots[number][0];
export type BuildOption = { slot: BuildSlot; item: Product; rec?: BuildRecommendation };

export const buildStatusLabels = {
  compatible: 'Phù hợp', warning: 'Có lưu ý', unknown: 'Thiếu thông số',
  incompatible: 'Xung đột', out_of_stock: 'Hết hàng',
};

const rank = { compatible: 0, warning: 1, unknown: 2, incompatible: 3, out_of_stock: 4 };

export function sortBuildOptions(a: BuildOption, b: BuildOption) {
  return rank[a.rec?.status ?? 'unknown'] - rank[b.rec?.status ?? 'unknown']
    || a.item.price - b.item.price || a.item.sku.localeCompare(b.item.sku);
}

export function groupBuildOptions(products: Product[], suggestions: Record<string, BuildRecommendation[]> | null) {
  return new Map(buildSlots.map(([slot, category]) => {
    const recommendations = new Map(suggestions?.[slot]?.map(rec => [rec.sku, rec]));
    const options = products.filter(item => item.category.id === category)
      .map(item => ({ slot, item, rec: recommendations.get(item.sku) })).sort(sortBuildOptions);
    return [slot, options] as const;
  }));
}

export function visibleBuildOptions(options: BuildOption[], selectedSku: string | undefined, hasRecommendations: boolean, showAll: boolean) {
  return options.filter(({ item, rec }) =>
    showAll || !hasRecommendations || item.sku === selectedSku || rec?.status === 'compatible' || rec?.status === 'warning');
}

export function normalizeBuildSearch(value: string) {
  return value.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').trim();
}

export function matchesBuildSearch(item: Product, words: string[]) {
  const text = normalizeBuildSearch([
    item.name, item.sku, item.brand?.name, item.category.name,
    item.specs?.socket, item.specs?.ram_type, item.specs?.form_factor,
  ].join(' '));
  return words.every(word => text.includes(word));
}
