import { test, expect } from '@playwright/test';

test.describe('Phase 12: Column Lineage, Impact Graph, Compatibility Scorecard & Strict EN Gate', () => {
  test('Graph Impact/Lineage/Column-Trace, Save Snapshot & Compatibility Scorecard APIs pass', async ({ request }) => {
    // Downstream Impact on ADSO ZBW_POIT shows ZCP_EKPO and ZBW_Q001
    const impRes = await request.get('/api/v1/graph/flow/ZBW_POIT?mode=full&direction=impact');
    expect(impRes.status()).toBe(200);
    const imp = await impRes.json();
    expect(imp.impact_summary.downstream_count).toBeGreaterThanOrEqual(2);
    expect(imp.impact_summary.affected_views).toContain('ZCP_EKPO');
    expect(imp.impact_summary.affected_queries).toContain('ZBW_Q001');

    // Column-level trace for MENGE on ZBW_Q001 highlights nodes and includes standalone SVG
    const trRes = await request.get('/api/v1/graph/flow/ZBW_Q001?mode=data&direction=lineage&trace_column=MENGE');
    expect(trRes.status()).toBe(200);
    const tr = await trRes.json();
    expect(tr.highlighted_node_ids.length).toBeGreaterThanOrEqual(3);
    expect(tr.column_lineage_trace.length).toBeGreaterThanOrEqual(3);
    expect(tr.flow_svg).toContain('<svg');

    // Save snapshot & fetch standalone SVG download
    const saveRes = await request.post('/api/v1/graph/flow/ZBW_Q001/save', {
      data: { mode: 'full', direction: 'full', trace_column: 'MENGE' },
    });
    expect(saveRes.status()).toBe(200);
    expect((await saveRes.json()).status).toBe('saved');

    const svgRes = await request.get('/api/v1/graph/flow/ZBW_Q001/svg?trace_column=MENGE');
    expect(svgRes.status()).toBe(200);
    expect(svgRes.headers()['content-type']).toContain('image/svg+xml');

    // Pre-Migration Compatibility Scorecard API
    const scRes = await request.get('/api/v1/classify/compatibility/ZBW_Q001');
    expect(scRes.status()).toBe(200);
    const sc = await scRes.json();
    expect(sc.readiness_score_pct).toBeGreaterThan(0);
    expect(sc.feature_counts.calculated_key_figures).toBeGreaterThanOrEqual(1);
  });

  test('UI Step 1 renders Lineage/Impact/Trace/Save/SVG controls & Step 5 displays Strict EN Language Gate', async ({ page }) => {
    test.setTimeout(120000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    await page.getByRole('button', { name: /Next: Select BW Objects/i }).click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 15000 });
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();

    await expect(page.getByText('Analysis Mode')).toBeVisible({ timeout: 20000 });
    await expect(page.getByText('Trace Direction')).toBeVisible();
    await expect(page.getByText('Column-Level Trace')).toBeVisible();
    await expect(page.getByRole('button', { name: /Save Flow/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /Export SVG/i })).toBeVisible();

    // Check Step 4 BEx Measures/CKF and Step 5 Strict EN gate
    await page.getByRole('button', { name: '4. BEx Analytic Model' }).click();
    await expect(page.getByRole('tab', { name: /Measures & CKF\/RKF/i })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('OLAP Readiness')).toHaveCount(0);

    await page.getByRole('button', { name: '5. Validate & Deliver' }).click();
    await expect(page.getByText(/Source-to-Space Language Compatibility \(EN\)/i)).toBeVisible({ timeout: 25000 });
  });
});
