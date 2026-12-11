import { test, expect } from '@playwright/test';

test.describe('Phase 10: Datasphere CSN v2.0 CQN, Interactive Flow SVG, Mapping Matrix & Non-Blur Switching', () => {
  test('API returns CQN AST ($version=2.0), Pure-SELECT SQL (no WITH), Datasphere Consumption View + CLI AM, and /graph/flow nodes+mappings', async ({ request }) => {
    const flowRes = await request.get('/api/v1/graph/flow/ZCP_EKPO');
    expect(flowRes.status()).toBe(200);
    const flow = await flowRes.json();
    expect(flow.nodes.length).toBeGreaterThanOrEqual(2);
    expect(flow.edges.length).toBeGreaterThanOrEqual(1);
    expect(flow.field_mappings.length).toBeGreaterThanOrEqual(1);

    const cpComp = await request.post('/api/v1/generate/flow/composite-provider/compile', {
      data: {
        tech_name: 'ZSAM_SO_CP',
        target_name: 'ZSAM_SO_CP',
        bundle_dependencies: true,
      },
    });
    expect(cpComp.status()).toBe(200);
    const cpData = await cpComp.json();
    expect(cpData.csn.$version).toBe('2.0');
    expect(cpData.csn.$schema).toBeUndefined();
    const cpDef = cpData.csn.definitions['ZSAM_SO_CP'];
    expect(typeof cpDef.query).toBe('object');
    expect(cpDef.query.SELECT || cpDef.query.SET).toBeTruthy();
    expect(cpData.sql.trim().toUpperCase().startsWith('WITH')).toBe(false);

    const bexEmpty = await request.get('/api/v1/generate/flow/bex-query/ZSAM_PR_Q02');
    expect(bexEmpty.status()).toBe(200);
    expect((await bexEmpty.json()).is_empty_shell).toBe(true);

    const bexComp = await request.post('/api/v1/generate/flow/bex-query/compile', {
      data: { tech_name: 'ZBW_Q001', target_name: 'ZBW_Q001', bundle_dependencies: true },
    });
    expect(bexComp.status()).toBe(200);
    const bexData = await bexComp.json();
    const amDef = bexData.csn.definitions['ZBW_Q001'];
    expect(amDef.kind).toBe('entity');
    expect(amDef['@Analytics.analyticModel']).toBe(true);
    expect(amDef.query?.SELECT?.from?.ref).toEqual(['ZCP_EKPO']);
    expect(bexData.analytic_model_cli_csn.definitions['ZBW_Q001'].kind).toBe('analyticModel');
  });

  test('UI renders Interactive Flow SVG, Field Mapping Matrix, Empty Shell notice, and Clean Object Switch via Page 2 -> Page 3', async ({ page }) => {
    test.setTimeout(120000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    await expect(page.getByText('BW Morph', { exact: true })).toBeVisible({ timeout: 20000 });
    await page.getByRole('button', { name: /Next: Select BW Objects/i }).click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();

    // 1. Page 3 renders Interactive Flow SVG + Mapping Matrix directly on Step 1
    await expect(page.locator('.bw-flow-wrap svg')).toBeVisible({ timeout: 20000 });
    await expect(page.locator('.bw-flow-node').first()).toBeVisible();

    // Open Complete Table & Column Mapping tab
    await page.getByRole('tab', { name: /Complete Table & Column Mapping/i }).click();
    await expect(page.getByPlaceholder(/Type field name, table, or role/i)).toBeVisible({ timeout: 10000 });

    // Walk into Step 5: Validate & Deliver unified scenario bundle
    await page.getByRole('button', { name: '5. Validate & Deliver' }).click();
    await expect(page.getByText(/Unified Pre-Import Quality Gate/i).first()).toBeVisible({ timeout: 25000 });
    await expect(page.getByText(/All Pre-Import Gates PASSED/i)).toBeVisible({ timeout: 25000 });
    await expect(page.getByRole('button', { name: /Download \.zip Package/i })).toBeVisible({ timeout: 15000 });

    // Navigate back to Page 2 via top-left Back button, switch to ZSAM_PR_Q02 & inspect empty draft shell notice in Step 4
    await expect(page.getByText('Advanced: Individual Object Studios & Full Export')).toHaveCount(0);
    await page.getByRole('button', { name: /← Back/i }).click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 15000 });
    await page.getByRole('combobox', { name: /Select BW Object/i }).click();
    await page.getByRole('option', { name: /ZSAM_PR_Q02/i }).first().click();
    await expect(page.locator('table.ms-table').last().getByText('ZSAM_PR_Q02')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();

    await expect(page.getByRole('button', { name: '4. BEx Analytic Model' })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: '4. BEx Analytic Model' }).click();
    await expect(page.getByText(/Empty Draft Query Shell in SAP BW/i)).toBeVisible({ timeout: 20000 });
  });
});
