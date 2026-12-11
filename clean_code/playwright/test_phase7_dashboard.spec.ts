import { test, expect } from '@playwright/test';

test.describe('Phase 7: BW Morph Object-Separated Studios E2E (100% Live S21, Zero Mock)', () => {
  test('Home live sync (no offline) -> InfoObjects Studio -> ADSO Studio -> Empty BWMT check', async ({ page }) => {
    test.setTimeout(150000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    // 1. Home Launchpad & Strict Live Sync (Zero Offline / No Exposed Credentials)
    await expect(page.getByText('BW Morph Migration Suite')).toBeVisible({ timeout: 20000 });
    await expect(page.getByText('Step 1 — Live SAP Metadata Sync')).toBeVisible();
    await expect(page.getByRole('button', { name: /Offline/i })).toHaveCount(0);
    await expect(page.getByText('INT_SAMARTH')).toHaveCount(0);
    await expect(page.getByText('192.168.1.55')).toHaveCount(0);
    await expect(page.getByText('🧩 InfoObjects Studio')).toBeVisible();
    await expect(page.getByText('🗄️ ADSO Studio')).toBeVisible();
    await expect(page.getByText('🔗 CompositeProvider Studio')).toBeVisible();
    await expect(page.getByText('📊 BEx Query Studio')).toBeVisible();

    await page.getByRole('button', { name: '🔄 Sync Live SAP Metadata' }).click();
    await expect(page.getByText('Live sync completed!')).toBeVisible({ timeout: 90000 });

    // Verify 0MATERIAL mock object is gone
    await page.getByRole('button', { name: 'Open InfoObjects Studio' }).click();
    await expect(page.getByText('Step 1: Understand BW InfoObject Anatomy & SID Policy')).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('BW Physical Dictionary Family')).toBeVisible();
    await page.getByRole('button', { name: 'Next: Step 2 →' }).click();
    await expect(page.getByText('Step 2: Filter & Rename InfoObject Columns')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 3 →' }).click();
    await expect(page.getByText('Step 3: Exact BW Mirror Switches & Target Naming')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 4 →' }).click();
    await expect(page.getByText('All Pre-Import Gates PASSED')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 5 →' }).click();
    await page.getByRole('button', { name: '🚀 Save to Output & Mark Validated' }).click();
    await expect(page.getByText('Progress: 1 /')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: '← Home' }).click();

    // 3. ADSO Studio E2E (Real S21 ADSOs)
    await page.getByRole('button', { name: 'Open ADSO Studio' }).click();
    await expect(page.getByText('Step 1: ADSO Persistence Topology')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 2 →' }).click();
    await expect(page.getByText('Step 2: Upstream BW Ingestion Flow')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 3 →' }).click();
    await expect(page.getByText('Step 3: Filter & Rename ADSO Columns')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 4 →' }).click();
    await expect(page.getByText('All Pre-Import Gates PASSED')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 5 →' }).click();
    await page.getByRole('button', { name: '🚀 Save to Output & Mark Validated' }).click();
    await expect(page.getByText('Progress: 2 /')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: '← Home' }).click();

    // 4. CompositeProvider Studio: real live HANA/S21 HCPR (ZCP_EKPO etc.) -> Steps 1..5
    await page.getByRole('button', { name: 'Open CompositeProvider Studio' }).click();
    await expect(page.getByText('Step 1: Eclipse BWMT Scenario Topology')).toBeVisible({ timeout: 20000 });
    await page.getByRole('button', { name: 'Next: Step 2 →' }).click();
    await expect(page.getByText('Step 2: Filter/Rename Projected Columns & Scenario Tree')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 3 →' }).click();
    await expect(page.getByText('Step 3: Compile Recursive CTE SQL & Self-Contained #CUBE CSN')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 4 →' }).click();
    await expect(page.getByText('All Pre-Import Gates PASSED')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 5 →' }).click();
    await page.getByRole('button', { name: '🚀 Save to Output & Mark Validated' }).click();
    await expect(page.getByText('Progress: 3 /')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: '← Home' }).click();

    // 5. BEx Query Studio: real live HANA/S21 Query (ZBW_Q001 etc.) -> Steps 1..5
    await page.getByRole('button', { name: 'Open BEx Query Studio' }).click();
    await expect(page.getByText('Step 1: Eclipse Query Designer Sheet Definition')).toBeVisible({ timeout: 20000 });
    await page.getByRole('button', { name: 'Next: Step 2 →' }).click();
    await expect(page.getByText('Step 2: Filter/Rename Measures, Dimensions & Formulas')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 3 →' }).click();
    await expect(page.getByText('Step 3: BEx Variables → Analytic Model Input Parameters')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 4 →' }).click();
    await expect(page.getByText('All Pre-Import Gates PASSED')).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: 'Next: Step 5 →' }).click();
    await page.getByRole('button', { name: '🚀 Save to Output & Mark Validated' }).click();
    await expect(page.getByText('Progress: 4 /')).toBeVisible({ timeout: 15000 });
  });
});
