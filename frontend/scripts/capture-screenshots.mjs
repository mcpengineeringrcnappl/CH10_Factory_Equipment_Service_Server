import { chromium } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';

const directory = fileURLToPath(new URL('../../docs/screenshots/', import.meta.url));
await mkdir(directory, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 1050 }, reducedMotion: 'reduce' });
const base = process.env.BASE_URL ?? 'http://127.0.0.1:5183';
const errors = [];
page.on('pageerror', error => errors.push(error.message));
async function capture(name) {
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: resolve(directory, name + '.png'), fullPage: true });
  console.log(name);
}
async function visit(path) { await page.goto(base + path); await page.waitForLoadState('networkidle'); }
try {
  await visit('/');
  await page.getByRole('button', { name: /CNC-104/ }).waitFor();
  await capture('01-equipment-overview');
  await visit('/workflow?machine=CNC-104');
  await page.getByRole('button', { name: 'Preview service', exact: true }).click();
  await page.getByRole('button', { name: 'Review approval' }).waitFor();
  await capture('02-service-preview');
  await page.getByRole('button', { name: 'Review approval' }).click();
  await page.getByRole('dialog').waitFor();
  await capture('03-approval-dialog');
  await page.getByRole('dialog').getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Approve work order', exact: true }).click();
  await page.getByText(/Equipment state is unchanged/).waitFor();
  await capture('04-approved-work-order');
  const screens = [
    ['/capabilities', '05-mcp-capabilities'],
    ['/knowledge/about', '06-about-project'],
    ['/knowledge/code', '07-explain-the-code'],
    ['/knowledge/glossary', '08-term-glossary'],
    ['/knowledge/tools', '09-tools-frameworks'],
    ['/understanding?topic=architecture', '10-understanding'],
    ['/api', '11-api-explorer'],
    ['/docs', '12-swagger'],
    ['/history', '13-history'],
  ];
  for (const [path, name] of screens) { await visit(path); await capture(name); }
  await visit('/');
  await page.getByLabel('Demo identity').selectOption('demo-admin');
  await page.getByRole('link', { name: 'Administration', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Enable machine_status', exact: true }).waitFor();
  await capture('14-administration');
  await page.setViewportSize({ width: 390, height: 844 });
  await visit('/');
  await page.getByRole('button', { name: /CNC-104/ }).waitFor();
  await capture('15-equipment-mobile');
  await visit('/knowledge/code');
  await capture('16-code-mobile');
  if (errors.length) throw new Error(errors.join('\n'));
} finally { await browser.close(); }