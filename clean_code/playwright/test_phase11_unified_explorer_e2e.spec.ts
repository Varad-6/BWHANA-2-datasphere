import { test, expect } from '@playwright/test';

test.describe('Phase 11: Enterprise BW InfoArea Explorer + 5-Step Connected Scenario Pipeline', () => {
  test('Explorer Tree & Scenario Bundle API verify ZAIS_BW / ZSAM_MM_PR / ZSAM_SO_IA and fixed UNIT/CUKY types', async ({ request }) => {
    const expRes = await request.get('/api/v1/repository/explorer-tree?include_standard=false');
    expect(expRes.status()).toBe(200);
    const exp = await expRes.json();
    const areaCodes = exp.infoareas.map((a: any) => a.infoarea);
    expect(areaCodes).toContain('ZAIS_BW');
    expect(areaCodes).toContain('ZSAM_MM_PR');
    expect(areaCodes).toContain('ZSAM_SO_IA');
    expect(Array.isArray(exp.all_objects)).toBe(true);
    expect(exp.total_objects).toBe(exp.all_objects.length);
    expect(exp.all_objects.length).toBeGreaterThan(10);
    const allNames = exp.all_objects.map((o: any) => o.tech_name);
    expect(allNames).toContain('ZCP_EKPO');
    expect(allNames).toContain('ZBW_POIT');
    expect(allNames).toContain('ZSAM_VBAP_DS');

    // Verify fixed InfoObject type on ZCP_EKPO (no BWCORE:BWELEMENT) and inherited PK EBELN
    const cpObj = await (await request.get('/api/v1/repository/object/ZCP_EKPO')).json();
    const meins = cpObj.raw_metadata.fields.find((f: any) => f.name === 'MEINS');
    const ebeln = cpObj.raw_metadata.fields.find((f: any) => f.name === 'EBELN');
    expect(meins.type).toBe('UNIT');
    expect(meins.length).toBe(3);
    expect(ebeln.is_key).toBe(true);

    // Unified Scenario Bundle validates end-to-end for ZBW_Q001
    const bndRes = await request.post('/api/v1/generate/scenario/bundle', {
      data: { root_tech_name: 'ZBW_Q001' },
    });
    expect(bndRes.status()).toBe(200);
    const bnd = await bndRes.json();
    expect(bnd.validation.valid).toBe(true);
    expect(bnd.csn.$version).toBe('2.0');
    expect(bnd.csn.definitions.ZBW_Q001.kind).toBe('entity');
    expect(bnd.csn.definitions.ZBW_Q001['@Analytics.analyticModel']).toBe(true);
    expect(bnd.csn.definitions.ZBW_Q001.query?.SELECT?.from?.ref).toEqual(['ZCP_EKPO']);
    expect(bnd.csn.definitions.ZBW_Q001_AM?.kind).toBe('analyticModel');
    expect(bnd.csn.definitions.ZBW_Q001_AM?.source?.ref).toEqual(['ZCP_EKPO']);
    expect(bnd.csn.definitions.ZCP_EKPO['@Analytics.dataCategory']).toBe('#CUBE');
    expect(bnd.csn.definitions.ZBW_POIT['@Analytics.dataCategory']).toBe('#FACT');

    // ZSAM_PR_Q01 bundle must include DataSource, InfoSource, both Transformations, ADSO, CP, InfoObject & Query View cleanly
    const prRes = await request.post('/api/v1/generate/scenario/bundle', {
      data: { root_tech_name: 'ZSAM_PR_Q01' },
    });
    expect(prRes.status()).toBe(200);
    const prBnd = await prRes.json();
    expect(prBnd.validation.valid).toBe(true);
    const prDefs = prBnd.csn.definitions;
    expect(prDefs.ZSAM_EBAN_DS?.elements?.BANFN).toBeTruthy();
    expect(prDefs.ZSAM_PR_IS01?.elements?.BANFN).toBeTruthy();
    expect(prDefs.V_ZSAM_EBAN_DS_TO_ZSAM_PR_IS01).toBeTruthy();
    expect(prDefs.V_ZSAM_PR_IS01_TO_ZSAM_PR01).toBeTruthy();
    expect(prDefs.ZSAM_PR01).toBeTruthy();
    expect(prDefs.ZSAM_PR_CP).toBeTruthy();
    expect(prDefs.ZSAM_PR_Q01?.kind).toBe('entity');
    expect(prDefs['0UNIT']).toBeTruthy();

    // ZAIS_EKPO colliding ADSO bundle (ZBW_EKPO) must pass all gates with populated keys & INT1 -> cds.Integer
    const ekpoRes = await request.post('/api/v1/generate/scenario/bundle', {
      data: { root_tech_name: 'ZAIS_EKPO' },
    });
    expect(ekpoRes.status()).toBe(200);
    const ekpoBnd = await ekpoRes.json();
    expect(ekpoBnd.validation.valid).toBe(true);
    const ekpoDefs = ekpoBnd.csn.definitions;
    expect(ekpoDefs.ZBW_EKPO?.elements?.EBELN?.key).toBe(true);
    expect(ekpoDefs.ZBW_EKPO?.elements?.EBELP?.key).toBe(true);
    expect(ekpoDefs.ZBW_EKPO?.elements?.EBELP?.type).toBe('cds.Integer');
    expect(ekpoDefs.ZAIS_ZEKPO?.elements?.MENGE?.precision).toBe(8);
    expect(ekpoDefs.ZAIS_ZEKPO?.elements?.MENGE?.scale).toBe(3);
    expect(ekpoDefs.ZAIS_ZEKPO?.elements?.KTMNG?.precision).toBe(8);
    expect(ekpoDefs.ZAIS_ZEKPO?.elements?.KTMNG?.scale).toBe(3);
    expect(ekpoDefs.ZAIS_EKPO_CHANGELOG?.elements?.EBELN?.key).toBe(true);
    expect(ekpoBnd.main_view_name).toBe('MAIN_VIEW_ZAIS_EKPO');
    expect(ekpoDefs.MAIN_VIEW_ZAIS_EKPO?.kind).toBe('entity');
    expect(ekpoDefs.MAIN_VIEW_ZAIS_EKPO?.['@Analytics.dataCategory']).toBe('#CUBE');
    expect(ekpoDefs.MAIN_VIEW_ZAIS_EKPO?.query?.SET?.args?.length).toBeGreaterThan(2);
    expect(bnd.main_view_name).toBe('MAIN_VIEW_ZBW_Q001');
    expect(bnd.csn.definitions.MAIN_VIEW_ZBW_Q001?.kind).toBe('entity');
  });

  test('UI navigates Landing -> Page 2 Object Picker -> Page 3 Pipeline Steps 1-5 smoothly', async ({ page }) => {
    test.setTimeout(120000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    // Page 1 -> Page 2
    await page.getByRole('button', { name: /Select BW Objects/i }).click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 20000 });
    await expect(page.getByRole('combobox', { name: /Filter by BW Object Type/i })).toBeVisible();
    await expect(page.getByRole('combobox', { name: /Select BW Object/i })).toBeVisible();
    await expect(page.getByText('Filter Tree Folders')).toHaveCount(0);
    await expect(page.getByText('End-to-End Business Scenarios')).toHaveCount(0);

    // Filter 1 -> ADSO (Storage) -> ZAIS_EKPO -> Proceed to Page 3
    await page.getByRole('combobox', { name: /Filter by BW Object Type/i }).click();
    await page.getByRole('option', { name: /ADSO \(Storage\)/i }).first().click();
    await expect(page.locator('table.ms-table').last().getByText('ZAIS_EKPO')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();

    await expect(page.locator('.bw-flow-wrap svg', { hasText: 'ZAIS_EKPO' })).toBeVisible({ timeout: 15000 });
    expect(await page.locator('.bw-flow-wrap svg clipPath').count()).toBeGreaterThan(0);
    await expect(page.getByText('View → Consumption')).toHaveCount(0);
    await page.getByRole('button', { name: '5. Validate & Deliver' }).click();
    await expect(page.getByText(/All Pre-Import Gates PASSED/i)).toBeVisible({ timeout: 20000 });
    await expect(page.getByText(/MAIN_VIEW_ZAIS_EKPO/).first()).toBeVisible({ timeout: 10000 });

    // Back to Page 2 via top-left Back button -> CompositeProvider -> ZSAM_SO_CP -> Proceed to Page 3 -> walk Steps 1-5
    await page.getByRole('button', { name: /← Back/i }).click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 15000 });
    await page.getByRole('combobox', { name: /Filter by BW Object Type/i }).click();
    await page.getByRole('option', { name: /CompositeProvider/i }).first().click();
    await expect(page.locator('table.ms-table').last().getByText('ZCP_EKPO')).toBeVisible({ timeout: 15000 });
    await page.getByRole('combobox', { name: /Select BW Object/i }).click();
    await page.getByRole('option', { name: /ZSAM_SO_CP/i }).first().click();
    await expect(page.locator('table.ms-table').last().getByText('ZSAM_SO_CP')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();

    await expect(page.locator('.bw-flow-wrap svg', { hasText: 'ZSAM_SO_CP' })).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: '2. Sources & ADSOs' }).click();
    await expect(page.getByText('Base Storage Layer')).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/ADSO\s+ZSAM_SO01/i)).toBeVisible({ timeout: 15000 });

    await page.getByRole('button', { name: '3. Views (#CUBE)' }).click();
    await expect(page.getByText('Transformations & CompositeProvider Virtual')).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/CompositeProvider\s+ZSAM_SO_CP/i)).toBeVisible({ timeout: 15000 });

    await page.getByRole('button', { name: '4. BEx Analytic Model' }).click();
    await expect(page.getByText('Consumption Layer')).toBeVisible({ timeout: 15000 });

    await page.getByRole('button', { name: '5. Validate & Deliver' }).click();
    await expect(page.getByText(/All Pre-Import Gates PASSED/i)).toBeVisible({ timeout: 20000 });
    const zipBtn = page.getByRole('button', { name: /Download \.zip Package/i });
    await expect(zipBtn).toBeVisible({ timeout: 15000 });
    const zipBox = await zipBtn.boundingBox();
    expect(zipBox).not.toBeNull();
    expect(zipBox!.y).toBeLessThan(650);
    await expect(page.getByText('Advanced: Individual Object Studios & Full Export')).toHaveCount(0);
  });
});
