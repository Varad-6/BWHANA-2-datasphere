import { test, expect } from '@playwright/test';

test.describe('Phase 9: Offline Cached Workspace, Fast Health Check & Keep-Alive Diagnostics', () => {
  test('Health check responds < 1.5s, keepalive toggles safely, and .zip package works offline', async ({ request }) => {
    const t0 = Date.now();
    const healthRes = await request.get('/api/v1/health');
    const elapsedMs = Date.now() - t0;
    expect(healthRes.status()).toBe(200);
    expect(elapsedMs).toBeLessThan(1500);

    const connRes = await request.get('/api/v1/scan/connectivity-check');
    expect(connRes.status()).toBe(200);
    const conn = await connRes.json();
    expect(conn.read_only).toBe(true);
    expect(conn.cached_objects_count).toBeGreaterThan(0);

    // Toggle Keep-Alive ON then OFF safely (never mutates SAP)
    const onRes = await request.post('/api/v1/scan/keepalive/toggle', { data: { enabled: true } });
    expect(onRes.status()).toBe(200);
    expect((await onRes.json()).enabled).toBe(true);

    const offRes = await request.post('/api/v1/scan/keepalive/toggle', { data: { enabled: false } });
    expect(offRes.status()).toBe(200);
    expect((await offRes.json()).enabled).toBe(false);

    // Verify cached Top-Down scope + export-package .zip work completely offline
    const scopeRes = await request.get('/api/v1/graph/scope/ZBW_Q001');
    expect(scopeRes.status()).toBe(200);
    expect((await scopeRes.json()).stages.views_ordered).toContain('ZCP_EKPO');

    const zipRes = await request.get('/api/v1/generate/export-package');
    expect(zipRes.status()).toBe(200);
    const zipBytes = await zipRes.body();
    expect(zipBytes.slice(0, 2).toString('utf8')).toBe('PK');
  });

  test('UI renders Landing -> Object Selection + Sidebar -> Pipeline with zero leaked credentials', async ({ page }) => {
    test.setTimeout(90000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    // Page 1: Minimal Centered Landing
    await expect(page.getByText('BW Morph', { exact: true })).toBeVisible({ timeout: 20000 });
    await expect(page.getByRole('button', { name: /Select BW Objects/i })).toBeVisible({ timeout: 15000 });

    // Navigate to Page 2: Sync, Explore & Export with Ease (no sidebar, top-left Back)
    await page.getByRole('button', { name: /Select BW Objects/i }).click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: /← Back/i })).toBeVisible();
    await expect(page.locator('[data-testid="stSidebar"]')).toHaveCount(0);

    // Keep-Alive toggle directly inside Page 2 Sync bar
    await expect(page.getByRole('button', { name: /Keep-Alive/i })).toBeVisible({ timeout: 10000 });

    // Verify no leaked credentials
    await expect(page.getByText('DINESH_S')).toHaveCount(0);
    await expect(page.getByText('INT_Varad')).toHaveCount(0);
    await expect(page.getByText('Password@123')).toHaveCount(0);
    await expect(page.getByText('Mysap@2026')).toHaveCount(0);
    await expect(page.getByText('192.168.1.55')).toHaveCount(0);

    // Proceed to Page 3: Migration Pipeline (top-left Back visible)
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();
    await expect(page.getByRole('button', { name: /← Back/i })).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: '1. BW Explorer & Flow' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('Advanced: Individual Object Studios & Full Export')).toHaveCount(0);
  });
});
