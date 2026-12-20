export function buildSharePath(code: string) {
  return '/build-pc?share=' + encodeURIComponent(code);
}
