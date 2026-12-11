import { test, expect } from '@playwright/test';

test.describe('Phase 8: Live HANA HDD Extraction, Top-Down Scope, Option B Propagation & Portable .zip Package', () => {
  test('API verifies live HANA status, Top-Down scope, Option B column edit propagation, and .zip package round-trip', async ({ request }) => {
    const healthRes = await request.get('/api/v1/health');
    expect(healthRes.status()).toBe(200);
    const health = await healthRes.json();
    expect(health.sap_read_only).toBe(true);
    expect(health.hana_configured).toBe(true);
    expect(health.hana_reachable).toBe(true);

    const hanaRes = await request.get('/api/v1/scan/hana-status');
    expect(hanaRes.status()).toBe(200);
    const hana = await hanaRes.json();
    expect(hana.reachable).toBe(true);
    expect(hana.read_only).toBe(true);

    const sqlHelperRes = await request.get('/api/v1/scan/dump-helper-sql?infoarea=ZAIS_BW');
    expect(sqlHelperRes.status()).toBe(200);
    const sqlHelper = await sqlHelperRes.json();
    expect(sqlHelper.sql).toContain('SAPHANADB.RSOHCPR');
    expect(sqlHelper.sql).toContain('ZAIS_BW');

    const scanRes = await request.get('/api/v1/scan/start?mode=live&limit=60');
    expect(scanRes.status()).toBe(200);
    const scanBody = await scanRes.json();
    expect(scanBody.hana_used).toBe(true);
    expect(scanBody.counts.COMPOSITE_PROVIDER).toBeGreaterThanOrEqual(1);
    expect(scanBody.counts.BEX_QUERY).toBeGreaterThanOrEqual(1);

    // Top-Down Scope Resolver from real BEx Query ZBW_Q001
    const scopeRes = await request.get('/api/v1/graph/scope/ZBW_Q001');
    expect(scopeRes.status()).toBe(200);
    const scope = await scopeRes.json();
    expect(scope.root_object).toBe('ZBW_Q001');
    expect(scope.stages.views_ordered).toContain('ZCP_EKPO');
    expect(scope.stages.base_adsos).toContain('ZBW_POIT');

    // Persist Option B edit on base ADSO ZBW_POIT and confirm propagation through ZCP_EKPO
    const mapSave = await request.post('/api/v1/repository/mapped-config/ZBW_POIT', {
      data: { column_renames: { EBELN: 'PO_DOC_ID' } },
    });
    expect(mapSave.status()).toBe(200);

    const cpCompile = await request.post('/api/v1/generate/flow/composite-provider/compile', {
      data: {
        tech_name: 'ZCP_EKPO',
        bundle_dependencies: true,
        strict_associations: true,
        view_mode: 'multi_view',
      },
    });
    expect(cpCompile.status()).toBe(200);
    const cpData = await cpCompile.json();
    expect(cpData.cte_sql_preview || cpData.sql).toContain('PO_DOC_ID');

    // Reset ZBW_POIT mapped_config cleanly
    await request.post('/api/v1/repository/mapped-config/ZBW_POIT', { data: {} });

    // Download portable .zip package and re-import via /scan/import-package
    const zipRes = await request.get('/api/v1/generate/export-package');
    expect(zipRes.status()).toBe(200);
    expect(zipRes.headers()['content-type']).toContain('application/zip');
    const zipBuffer = await zipRes.body();
    expect(zipBuffer.slice(0, 2).toString('utf8')).toBe('PK');

    const impRes = await request.post('/api/v1/scan/import-package', {
      multipart: {
        file: {
          name: 'bwmorph_package.zip',
          mimeType: 'application/zip',
          buffer: zipBuffer,
        },
      },
    });
    expect(impRes.status()).toBe(200);
    const impBody = await impRes.json();
    expect(impBody.source_kind).toBe('BWMORPH_PORTABLE_ZIP');
    expect(impBody.total_imported).toBeGreaterThan(0);
  });

  test('UI verifies Top-Down Scope Selector, Portable .zip controls, Multi-View toggle & zero leaked credentials', async ({ page }) => {
    test.setTimeout(120000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    await expect(page.getByText('SAP HTTP + HANA Dict: Read-Only Active')).toBeVisible({ timeout: 20000 });
    await expect(page.getByText('DINESH_S')).toHaveCount(0);
    await expect(page.getByText('INT_Varad')).toHaveCount(0);
    await expect(page.getByText('Password@123')).toHaveCount(0);
    await expect(page.getByText('Mysap@2026')).toHaveCount(0);
    await expect(page.getByText('192.168.1.55')).toHaveCount(0);

    await expect(page.getByText('🎯 Top-Down Scope Selector')).toBeVisible({ timeout: 15000 });
    await expect(page.getByRole('button', { name: '🗜️ Build Shareable Package (.zip)' })).toBeVisible();

    // Open CompositeProvider Studio and verify Export Mode toggle + ZCP_EKPO
    await page.getByRole('button', { name: 'Open CompositeProvider Studio' }).click();
    await expect(page.getByText('Step 1: Eclipse BWMT Scenario Topology')).toBeVisible({ timeout: 20000 });
    await page.getByRole('button', { name: 'Next: Step 2 →' }).click();
    await expect(page.getByText('Datasphere CSN View Export Mode')).toBeVisible({ timeout: 15000 });
  });
});
