/** 同一オリジンのファイル配信 API の画像だけを許す。 */
export function isAllowedImageSrc(src: string | undefined): boolean {
  if (!src) return false;
  let url: URL;
  try {
    // 文字列の先頭一致だけで判定すると `/\attacker.example` や `//attacker.example`
    // のように、ブラウザが別ホストとして解釈する書き方を見逃す。ブラウザと同じ規則で
    // 解決してからオリジンとパスを比べる。
    url = new URL(src, window.location.origin);
  } catch {
    return false;
  }
  return url.origin === window.location.origin && url.pathname.startsWith('/api/files/');
}
