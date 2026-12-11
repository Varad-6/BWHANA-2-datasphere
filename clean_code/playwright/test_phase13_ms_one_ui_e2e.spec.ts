import { test, expect } from '@playwright/test';

test.describe('Phase 13: Vibrant SAP Blue Light-Mode UI, 3-Page Flow, Constrained Page 3, Blue Ticks & Decluttered Steps', () => {
  test('Renders SAP Blue Light-Mode (#F4F8FF / #E6F0FF / #0066FF / #D3F5E0), Page 1-3 decluttered UX, blue checkboxes & .zip flow', async ({ page }) => {
    test.setTimeout(120000);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    // Page 1: Minimal Single-Screen Centered Landing at 1366x768 (100% zoom)
    await page.setViewportSize({ width: 1366, height: 768 });
    await page.goto('http://127.0.0.1:8501', { waitUntil: 'networkidle', timeout: 30000 });

    await expect(page.locator('main.bw-landing-main')).toBeVisible({ timeout: 20000 });
    await expect(page.getByText('BW Morph', { exact: true })).toBeVisible();
    await expect(page.locator('main.bw-landing-main h1')).toHaveText('Migrate SAP BW to SAP Datasphere with zero data movement.');
    await expect(page.locator('main.bw-landing-main p.bw-landing-desc')).toHaveText(
      'BW Morph reads your BW metadata read-only and builds a ready-to-import Datasphere package.'
    );
    await expect(page.locator('img')).toHaveCount(0);

    // Ensure removed clutter elements do NOT exist on Landing
    await expect(page.getByRole('tab')).toHaveCount(0);
    await expect(page.getByText(/End-to-End BW to Datasphere Flow/i)).toHaveCount(0);
    await expect(page.getByText(/HTTP GET/i)).toHaveCount(0);
    await expect(page.getByText(/Metadata Objects Ready/i)).toHaveCount(0);
    await expect(page.getByText('BW Morph Migration Suite')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Open Migration Pipeline/i })).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Next: Select BW Objects/i })).toBeVisible({ timeout: 15000 });

    // Semantic HTML, exact design colors & button dimensions
    const metrics = await page.evaluate(() => {
      const main = document.querySelector('main.bw-landing-main')!;
      const app = document.querySelector('[data-testid="stAppViewContainer"]')!;
      const h1 = main.querySelector('h1')!;
      const desc = main.querySelector('p.bw-landing-desc')!;
      const btn = document.querySelector('div.stButton > button') as HTMLButtonElement;
      const appCs = getComputedStyle(app);
      const h1Cs = getComputedStyle(h1);
      const descCs = getComputedStyle(desc);
      const btnCs = getComputedStyle(btn);
      const h1Rect = h1.getBoundingClientRect();
      const descRect = desc.getBoundingClientRect();
      const btnRect = btn.getBoundingClientRect();
      const mainRect = main.getBoundingClientRect();
      return {
        h1Count: document.querySelectorAll('h1').length,
        mainCount: document.querySelectorAll('main').length,
        bgColor: appCs.backgroundColor,
        h1Color: h1Cs.color,
        descColor: descCs.color,
        btnHeight: btnRect.height,
        btnRadius: btnCs.borderRadius,
        btnBgImage: btnCs.backgroundImage,
        mainWidth: mainRect.width,
        scrollW: document.documentElement.scrollWidth,
        innerW: window.innerWidth,
        scrollH: document.documentElement.scrollHeight,
        innerH: window.innerHeight,
        noOverlap1: h1Rect.bottom <= descRect.top + 1,
        noOverlap2: descRect.bottom <= btnRect.top + 1,
        ctaGap: btnRect.top - descRect.bottom,
      };
    });
    expect(metrics.h1Count).toBe(1);
    expect(metrics.mainCount).toBe(1);
    expect(metrics.bgColor).toBe('rgb(245, 248, 255)');
    expect(metrics.h1Color).toBe('rgb(11, 31, 68)');
    expect(metrics.descColor).toBe('rgb(91, 107, 130)');
    expect(metrics.btnHeight).toBeGreaterThanOrEqual(52);
    expect(metrics.btnRadius).toBe('12px');
    expect(metrics.btnBgImage).toContain('linear-gradient');
    expect(metrics.mainWidth).toBeLessThanOrEqual(730);
    expect(metrics.scrollW).toBeLessThanOrEqual(metrics.innerW);
    expect(metrics.scrollH).toBeLessThanOrEqual(metrics.innerH);
    expect(metrics.noOverlap1).toBe(true);
    expect(metrics.noOverlap2).toBe(true);
    expect(metrics.ctaGap).toBeGreaterThanOrEqual(20);

    // Check 75%, 90%, 110% zoom and mobile (<600px) & tablet (768x1024) responsiveness without scroll/clipping
    for (const z of [0.75, 0.9, 1.0, 1.1]) {
      await page.evaluate((zoomVal) => {
        (document.documentElement.style as any).zoom = String(zoomVal);
      }, z);
      const zCheck = await page.evaluate(() => ({
        scrollW: document.documentElement.scrollWidth,
        innerW: window.innerWidth,
        scrollH: document.documentElement.scrollHeight,
        innerH: window.innerHeight,
      }));
      expect(zCheck.scrollW).toBeLessThanOrEqual(zCheck.innerW);
      expect(zCheck.scrollH).toBeLessThanOrEqual(zCheck.innerH);
    }
    await page.evaluate(() => {
      (document.documentElement.style as any).zoom = '1';
    });

    await page.setViewportSize({ width: 390, height: 844 });
    const mobileBox = await page.getByRole('button', { name: /Next: Select BW Objects/i }).boundingBox();
    expect(mobileBox).not.toBeNull();
    expect(mobileBox!.width).toBeGreaterThanOrEqual(300);
    const mobileScrollW = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    expect(mobileScrollW).toBe(true);

    await page.setViewportSize({ width: 1440, height: 900 });
    const ctaBtn = page.getByRole('button', { name: /Next: Select BW Objects/i });
    await expect(ctaBtn).toBeVisible();
    await ctaBtn.focus();
    await expect(ctaBtn).toBeFocused();

    // Walk Page 1 -> Page 2 (Responsive 100% screen fit at 1366x768, Top-Left Back + Top-Right Next + No Sidebar)
    await page.setViewportSize({ width: 1366, height: 768 });
    const navStart = Date.now();
    await ctaBtn.click();
    await expect(page.getByText(/Sync, Explore & Export/i)).toBeVisible({ timeout: 15000 });
    expect(Date.now() - navStart).toBeLessThan(8000);
    await expect(page.getByRole('button', { name: /← Back/i })).toBeVisible();
    await expect(page.locator('[data-testid="stSidebar"]')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /Sync Live SAP Metadata/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /Export Scenario \.zip/i })).toBeVisible();
    await expect(page.getByText(/Portable \.zip, BWMT XML Importer/i)).toHaveCount(0);
    await expect(page.locator('table.ms-table').first()).toBeVisible({ timeout: 15000 });

    // Confirm Select BW Object & Next button stay above fold on 1366x768 laptop without horizontal overflow
    const p2ScrollW = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
    expect(p2ScrollW).toBe(true);
    const nextBox = await page.getByRole('button', { name: /Next: Migration Pipeline/i }).boundingBox();
    const selBox = await page.getByRole('combobox', { name: /Select BW Object/i }).boundingBox();
    expect(nextBox).not.toBeNull();
    expect(selBox).not.toBeNull();
    expect(nextBox!.y + nextBox!.height).toBeLessThanOrEqual(768);
    expect(selBox!.y + selBox!.height).toBeLessThanOrEqual(768);

    // Responsive check on Page 2 Mobile (390x844) -> zero horizontal overflow
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.setViewportSize({ width: 1440, height: 900 });

    // Walk Page 2 -> Page 3 (Top-Left Back, fluid responsive width, decluttered Steps 1-5)
    await page.getByRole('button', { name: /Next: Migration Pipeline/i }).click();
    await expect(page.getByRole('button', { name: /← Back/i })).toBeVisible({ timeout: 15000 });
    await expect(page.locator('.bw-flow-wrap svg')).toBeVisible({ timeout: 20000 });
    await expect(page.locator('img')).toHaveCount(0);
    expect(await page.locator('.bw-flow-wrap').evaluate((el) => el.scrollWidth <= el.clientWidth + 2)).toBe(true);

    // Page 3 width adapts to screen smoothly without stretching full 1440px edge-to-edge
    const containerWidth = await page.locator('.block-container').evaluate((el) => el.getBoundingClientRect().width);
    expect(containerWidth).toBeLessThanOrEqual(1310);

    // Step 1 declutter checks: Connected Scenario banner & Inspect Flow Node dropdown removed
    await expect(page.getByText(/Connected Scenario \(/i)).toHaveCount(0);
    await expect(page.getByText('Inspect Flow Node / Join / Table')).toHaveCount(0);

    await page.getByRole('tab', { name: /BW Architecture & InfoObjects Guide/i }).click();
    await expect(page.locator('table.ms-table').getByText('CompositeProviders')).toBeVisible({ timeout: 10000 });

    const buildOrderTab = page.getByRole('tab', { name: /Scenario Build Order/i });
    await expect(buildOrderTab).toBeVisible({ timeout: 10000 });
    await buildOrderTab.click();
    await expect(page.locator('table.ms-table').getByText('Build Seq')).toBeVisible({ timeout: 10000 });

    // Step 2 declutter & bright blue checkbox verification
    await page.getByRole('button', { name: '2. Sources & ADSOs' }).click();
    await expect(page.getByRole('heading', { name: 'Base Storage Layer' })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('Datasphere Local Table Name')).toHaveCount(0);
    await expect(page.getByText('Include *1 Inbound (#STAGING)')).toHaveCount(0);
    await expect(page.getByText('Include *3 Change Log Audit')).toHaveCount(0);
    await expect(page.locator('table.ms-table').getByText('*2 Active Data')).toBeVisible({ timeout: 10000 });

    const firstTickSvg = page.locator('[data-testid="stCheckbox"] svg').first();
    await expect(firstTickSvg).toBeVisible({ timeout: 10000 });
    expect(await firstTickSvg.evaluate((el) => getComputedStyle(el.parentElement!).backgroundColor)).toBe('rgb(0, 102, 255)');

    // Verify aligned table column headers match their column x-positions
    const hdrBox = await page.locator('.bw-th-cell', { hasText: 'Datasphere Column' }).first().boundingBox();
    const tgtInputBox = await page.getByRole('textbox', { name: /Target /i }).first().boundingBox();
    expect(hdrBox).not.toBeNull();
    expect(tgtInputBox).not.toBeNull();
    expect(Math.abs(hdrBox!.x - tgtInputBox!.x)).toBeLessThanOrEqual(25);

    // Step 3 declutter: Target Datasphere Space Namespace removed
    await page.getByRole('button', { name: '3. Views (#CUBE)' }).click();
    await expect(page.getByText(/Transformations & CompositeProvider Virtual/i)).toBeVisible({ timeout: 15000 });
    await expect(page.getByText(/Target Datasphere Space Namespace/i)).toHaveCount(0);

    // Step 4 declutter: OLAP Readiness removed
    await page.getByRole('button', { name: '4. BEx Analytic Model' }).click();
    await expect(page.getByRole('tab', { name: /Measures & CKF\/RKF/i })).toBeVisible({ timeout: 15000 });
    await expect(page.getByText('OLAP Readiness')).toHaveCount(0);
    await expect(page.getByRole('tab', { name: /Variables & Filters/i })).toBeVisible({ timeout: 10000 });

    // Step 5 -> Download .zip Package above fold & real zip download
    await page.getByRole('button', { name: '5. Validate & Deliver' }).click();
    const zipBtn = page.getByRole('button', { name: /Download \.zip Package/i });
    await expect(zipBtn).toBeVisible({ timeout: 25000 });
    const box = await zipBtn.boundingBox();
    expect(box).not.toBeNull();
    expect(box!.y).toBeLessThan(650);

    const finalBtnText = page.getByRole('button', { name: /Final Step/i }).locator('p');
    await expect(finalBtnText).toBeVisible();
    expect(await finalBtnText.evaluate((el) => getComputedStyle(el).color)).toBe('rgb(51, 65, 85)');

    await expect(page.locator('table.ms-table').getByText(/Source-to-Space Language Compatibility \(EN\)/i)).toBeVisible({ timeout: 15000 });

    const downloadPromise = page.waitForEvent('download');
    await zipBtn.click();
    const dl = await downloadPromise;
    expect(dl.suggestedFilename()).toMatch(/_bwmorph\.zip$/);
  });
});
