#!/usr/bin/env node
// 画面を実際に操作して、チャットの基本の流れが壊れていないかを確かめる（verify スキル）。
//
//   node scripts/verify/e2e-smoke.cjs [--url http://localhost:5173] [--out <dir>]
//
// 前提: api と web が起動していること（起動手順は .claude/skills/verify/SKILL.md）。
//
// 確かめること:
//   1. メッセージを送ると、ユーザーの吹き出しが出る
//   2. その後、アシスタントの返答か、エラーバナーのどちらかが出る
//      （API キーが無い環境ではエラーバナーになる。それも「失敗を正しく画面に出せる」確認になる）
//   3. 生のエラーペイロード（{'error': ...}）が画面に出ていない（ADR-0005）
//   4. 再読み込みしても、送ったメッセージが履歴に残っている（ADR-0004: 履歴を欠かさない）
//   5. ブラウザのコンソールにエラーが出ていない
//
// テストフレームワークにしていないのは、Claude が変更のたびに手早く回して、
// 結果（JSON とスクリーンショット）を読んで判断するための道具だから（ADR-0008: TDD はしない）。
// CommonJS にしているのは、グローバルに入った playwright を require で解決するため。

const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

function arg(name, fallback) {
  const i = process.argv.indexOf(name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
}

const url = arg('--url', 'http://localhost:5173');
const outDir = arg('--out', path.join(process.cwd(), '.verify'));
const text = `verify-smoke ${new Date().toISOString()}`;

async function main() {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const consoleErrors = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });

  const checks = {};
  try {
    await page.goto(url, { waitUntil: 'networkidle' });
    const input = page.getByLabel('メッセージ入力');
    await input.fill(text);
    await input.press('Enter');

    await page.locator('.message__text', { hasText: text }).first().waitFor({ timeout: 15_000 });
    checks.userMessageShown = true;

    // 返答（アシスタントの吹き出しに文字が入る）か、エラーバナーのどちらかを待つ。
    const assistant = page.locator('.message--assistant .message__bubble').last();
    const banner = page.getByRole('alert');
    await Promise.race([
      assistant.filter({ hasText: /\S/ }).waitFor({ timeout: 60_000 }),
      banner.waitFor({ timeout: 60_000 }),
    ]);
    checks.outcome = (await banner.count()) > 0 ? 'error-banner' : 'assistant-reply';
    checks.bannerText = (await banner.count()) > 0 ? (await banner.first().innerText()).trim() : null;

    const body = await page.locator('body').innerText();
    checks.noRawProviderError = !/\{'error'|"error":\s*\{/.test(body);
    await page.screenshot({ path: path.join(outDir, 'after-send.png'), fullPage: true });

    await page.reload({ waitUntil: 'networkidle' });
    // 再読み込み後は会話を選び直す必要がある。サイドバーの先頭の会話を開く。
    const first = page.locator('.conversation-item__button').first();
    if (await first.count()) await first.click();
    await page.locator('.message__text', { hasText: text }).first().waitFor({ timeout: 15_000 });
    checks.persistedAfterReload = true;
    await page.screenshot({ path: path.join(outDir, 'after-reload.png'), fullPage: true });
  } catch (err) {
    checks.failure = String(err && err.message ? err.message : err).split('\n')[0];
    await page.screenshot({ path: path.join(outDir, 'failure.png'), fullPage: true }).catch(() => {});
  } finally {
    await browser.close();
  }

  checks.consoleErrors = consoleErrors;
  const ok =
    !checks.failure &&
    checks.userMessageShown &&
    checks.noRawProviderError &&
    checks.persistedAfterReload;
  const result = { ok, url, screenshots: outDir, checks };
  console.log(JSON.stringify(result, null, 2));
  process.exit(ok ? 0 : 1);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
