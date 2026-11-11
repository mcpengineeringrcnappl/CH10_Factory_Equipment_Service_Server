import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { topics } from '../src/learning';

test('equipment filters, source context and accessible diagram', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: /Equipment overview/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /CNC-104/ })).toBeVisible();
  await expect(page.getByRole('img', { name: /Logical production flow/ })).toBeVisible();
  await expect(page.locator('.plant-map .map-id').first()).toHaveText('CNC-104');
  await page.getByRole('button', { name: 'Needs attention', exact: true }).click();
  await expect(page.locator('tbody tr')).toHaveCount(1);
  await page.getByRole('button', { name: /CNC-104/ }).click();
  await expect(page.getByText('sandbox://north/cnc-104', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'All equipment', exact: true }).click();
  await page.getByRole('textbox', { name: 'Search equipment' }).fill('ARM');
  await expect(page.locator('tbody tr')).toHaveCount(1);
});

test('preview, explicit approval, persisted work order and feedback', async ({ page }) => {
  await page.goto('/workflow?machine=CNC-104');
  await page.getByRole('button', { name: 'Preview service', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Review approval' })).toBeEnabled();
  await expect(page.getByText('pending approval', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Review approval' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Approve work order' })).toBeDisabled();
  await dialog.getByRole('checkbox').check();
  await dialog.getByRole('button', { name: 'Approve work order' }).click();
  await expect(dialog).not.toBeVisible();
  await expect(page.getByText(/Equipment state is unchanged/)).toBeVisible();
  await page.getByLabel('Reason', { exact: true }).fill('Useful provenance and safety context');
  await page.getByRole('button', { name: 'Save feedback' }).click();
  await expect(page.getByRole('button', { name: 'Feedback saved' })).toBeVisible();
  await page.getByRole('link', { name: 'History & audit' }).click();
  await expect(page.locator('.history-item').first()).toContainText('CNC-104');
  await page.getByRole('button', { name: 'Plant work orders' }).click();
  await expect(page.getByRole('cell', { name: 'CNC-104', exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'My audit events' }).click();
  await expect(page.getByText('approval / decided', { exact: true }).first()).toBeVisible();
});

test('MCP resource and versioned prompt are retrieved', async ({ page }) => {
  await page.goto('/workflow?machine=CNC-104');
  await page.getByRole('tab', { name: 'Machine resource' }).click();
  await expect(page.locator('.context-json')).toContainText('sandbox://north/cnc-104');
  await page.getByRole('tab', { name: 'Maintenance prompt' }).click();
  await expect(page.locator('.context-json')).toContainText('maintenance_brief');
  await expect(page.locator('.context-json')).toContainText('1.0');
});

test('OT security cannot approve and sees only its authorized plant', async ({ page }) => {
  await page.goto('/workflow?machine=CNC-104');
  await page.getByLabel('Demo identity').selectOption('demo-security');
  await page.getByRole('button', { name: 'Preview service', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Review approval' })).toBeDisabled();
  await expect(page.getByLabel('Plant workspace').locator('option')).toHaveCount(1);
  await expect(page.getByRole('link', { name: 'Administration', exact: true })).toHaveCount(0);
});

test('capabilities include real schemas and side-effect metadata', async ({ page }) => {
  await page.goto('/capabilities');
  await expect(page.locator('.capability')).toHaveCount(6);
  await page.getByRole('button', { name: 'Tools', exact: true }).click();
  await expect(page.locator('.capability')).toHaveCount(4);
  await page.locator('.capability').filter({ has: page.getByRole('heading', { name: 'decide_work_order', exact: true }) }).getByText('Input schema & contract').click();
  await expect(page.locator('.capability').filter({ hasText: 'decide_work_order' }).locator('pre').first()).toContainText('decision');
});

test('administrator settings persist and are enforced in workflow', async ({ page, request }) => {
  await page.goto('/');
  await page.getByLabel('Demo identity').selectOption('demo-admin');
  await page.getByRole('link', { name: 'Administration', exact: true }).click();
  const toggle = page.getByRole('checkbox', { name: 'Enable preview_work_order', exact: true });
  try {
    await expect(toggle).toBeChecked();
    await toggle.click();
    await expect(toggle).not.toBeChecked();
    await page.getByRole('link', { name: 'Maintenance workflow', exact: true }).click();
    await page.getByRole('button', { name: 'Preview service', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText('capability disabled');
    await expect(page.getByRole('alert')).toContainText('Correlation:');
  } finally {
    await request.patch('/api/v1/admin/capabilities/preview_work_order', { headers: { Authorization: 'Bearer demo-admin' }, data: { workspace: 'plant-north', enabled: true } });
  }
});

test('retryable failures show a correlation ID and recover', async ({ page }) => {
  await page.route('**/api/v1/machines?**', route => route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ error: { category: 'dependency_unavailable', message: 'Temporary test outage', retryable: true, correlation_id: 'browser-retry-test' } }) }));
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('browser-retry-test');
  await page.unroute('**/api/v1/machines?**');
  await page.getByRole('button', { name: 'Retry', exact: true }).click();
  await expect(page.getByRole('button', { name: /CNC-104/ })).toBeVisible();
});

test('API explorer executes a live GET and links Swagger', async ({ page }) => {
  await page.goto('/api');
  await expect(page.locator('.endpoint')).toHaveCount(17);
  await page.getByRole('textbox', { name: 'Search APIs' }).fill('/api/v1/health');
  const endpoint = page.locator('.endpoint');
  await endpoint.locator('summary').first().click();
  await endpoint.getByRole('button', { name: 'Run GET' }).click();
  await expect(page.getByLabel('API response')).toContainText('ready');
  await expect(page.getByRole('link', { name: 'Swagger UI' })).toHaveAttribute('href', '/docs');
});

for (const topic of topics) {
  test(`scores all seven ${topic.label} questions`, async ({ page }) => {
    await page.goto(`/understanding?topic=${topic.slug}`);
    await expect(page.getByRole('group')).toHaveCount(7);
    for (const [index, item] of topic.questions.entries()) await page.getByRole('group').nth(index).getByRole('radio', { name: item.options[item.correct], exact: true }).check();
    await page.getByRole('button', { name: 'Check answers', exact: true }).click();
    await expect(page.getByRole('heading', { name: '7 of 7 correct', exact: true })).toBeVisible();
  });
}

test('mobile layout, learning navigation and bottom assessment', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByRole('button', { name: /CNC-104/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('link', { name: 'Knowledge Base', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'About this Project', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await page.getByRole('link', { name: 'Term Glossary', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Term Glossary', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Open navigation' }).click();
  const navigation = page.getByRole('complementary', { name: 'Main navigation' });
  const links = navigation.getByRole('link');
  await expect(links.last()).toContainText('Check My Understanding');
});

for (const path of ['/', '/workflow', '/knowledge/code', '/understanding', '/api']) {
  test(`WCAG A/AA scan for ${path}`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState('networkidle');
    const report = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
    expect(report.violations).toEqual([]);
  });
}