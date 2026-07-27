import { test, expect } from '@playwright/test';

const stages = [
  'Find Land',
  'Analyze with AI',
  'Acquire Land',
  'Finance Project',
  'Develop Infrastructure',
  'Build Homes',
  'Sell or Rent',
  'Manage Assets',
  'Reinvest Profits',
];

const presets = [
  {
    name: 'Watson St. Assemblage',
    detail: 'Rock Hill, SC · 2.4 ac · 14 units',
    strategyMetric: 'Stabilized value',
  },
  {
    name: 'Saunders St. Infill',
    detail: 'Chester, SC · 0.8 ac · 4 units',
    strategyMetric: 'Gross sell-out',
  },
  {
    name: 'America St. Subdivision',
    detail: 'Rock Hill, SC · 5.1 ac · 26 units',
    strategyMetric: 'Stabilized value',
  },
];

function watchBrowserErrors(page) {
  const errors = [];
  page.on('console', (message) => {
    if (message.type() === 'error') {
      errors.push(message.text());
    }
  });
  page.on('pageerror', (error) => errors.push(error.message));
  return errors;
}

async function expectNoBrokenValues(page) {
  const bodyText = await page.locator('body').innerText();
  expect(bodyText).not.toMatch(/\b(?:NaN|undefined|Infinity)\b|\[object Object\]/);
}

async function expectStage(page, title, visibleText) {
  await expect(page.locator('.topbar-title')).toHaveText(title);
  await expect(page.getByText(visibleText, { exact: false }).first()).toBeVisible();
  await expectNoBrokenValues(page);
}

async function selectParcelAndAnalyze(page, parcel = 'Watson St. Assemblage') {
  await page.goto('/');
  await page.getByRole('button', { name: new RegExp(parcel, 'i') }).click();
  await expect(page.locator('.topbar-title')).toHaveText('Analyze with AI');
  await page.getByRole('button', { name: /Generate feasibility study/i }).click();
  await expect(page.getByRole('button', { name: 'Package for acquisition' })).toBeVisible();
}

test('loads all stages, locks future work, and selects every parcel preset', async ({ page }) => {
  const browserErrors = watchBrowserErrors(page);
  await page.goto('/');

  await expect(page.getByText('BuildSight AI').first()).toBeVisible();
  for (const [index, label] of stages.entries()) {
    const stageButton = page.getByRole('button', {
      name: new RegExp(`${index + 1}\\. ${label}`, 'i'),
    });
    await expect(stageButton).toBeVisible();
    if (index > 0) {
      await expect(stageButton).toBeDisabled();
    }
  }

  for (const preset of presets) {
    await page.goto('/');
    await page.getByRole('button', { name: new RegExp(preset.name, 'i') }).click();

    await expect(page.locator('.deal-chip-name')).toHaveText(preset.name);
    await expect(page.locator('.deal-chip-detail')).toHaveText(preset.detail);
    await expect(page.getByText(preset.strategyMetric, { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /2\. Analyze with AI/i })).toBeEnabled();
    for (let index = 2; index < stages.length; index += 1) {
      await expect(
        page.getByRole('button', {
          name: new RegExp(`${index + 1}\\. ${stages[index]}`, 'i'),
        }),
      ).toBeDisabled();
    }
    await expectNoBrokenValues(page);
  }

  expect(browserErrors).toEqual([]);
});

test('accepts a custom parcel and returns the complete mock feasibility study', async ({ page }) => {
  const browserErrors = watchBrowserErrors(page);
  await page.goto('/');

  await page.getByLabel('Parcel name').fill('Catawba River Test Site');
  await page.getByLabel('Market').fill('Fort Mill, SC');
  await page.getByLabel('Site size ac').fill('1.2');
  await page.getByLabel('Asking price $').fill('225000');
  await page.getByLabel('Target units').fill('9');
  await page.getByLabel('Product').selectOption('For-Sale Cottages');
  await page.getByLabel('Monthly rent $').fill('1750');
  await page.getByLabel('Finished value per unit $').fill('315000');
  await page.getByLabel('Infrastructure budget $').fill('360000');
  await page.getByLabel('Parcel note').fill('Sewer and water are available at the street.');
  await page.getByRole('button', { name: /Analyze this parcel/i }).click();

  await expect(page.locator('.deal-chip-name')).toHaveText('Catawba River Test Site');
  await expect(page.locator('.deal-chip-detail')).toHaveText(
    'Fort Mill, SC · 1.2 ac · 9 units',
  );
  await expect(page.getByText('Gross sell-out', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: /Generate feasibility study/i }).click();
  await expect(page.getByText('BUILDSIGHT VERDICT')).toBeVisible();
  await expect(page.locator('.verdict-title')).toHaveText('Proceed');
  await expect(page.locator('.confidence')).toContainText('%');
  await expect(page.getByText('ZONING & ENTITLEMENT', { exact: true })).toBeVisible();
  await expect(page.getByText('DEVELOPABLE YIELD', { exact: true })).toBeVisible();
  await expect(page.getByText('MARKET READ', { exact: true })).toBeVisible();
  await expect(page.getByText('RISK REGISTER', { exact: true })).toBeVisible();
  await expect(page.locator('.risk-item')).toHaveCount(3);
  await expect(page.getByText('Recommended next action —', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: /3\. Acquire Land/i })).toBeEnabled();
  await expectNoBrokenValues(page);

  expect(browserErrors).toEqual([]);
});

test('completes the rental workflow, updates finance, reopens stages, and reinvests', async ({ page }) => {
  const browserErrors = watchBrowserErrors(page);
  await selectParcelAndAnalyze(page);

  await page.getByRole('button', { name: 'Package for acquisition' }).click();
  await expectStage(page, 'Acquire Land', 'LETTER OF INTENT · DRAFT');

  await page.getByRole('button', { name: /2\. Analyze with AI/i }).click();
  await expectStage(page, 'Analyze with AI', 'BUILDSIGHT VERDICT');
  await page.getByRole('button', { name: /3\. Acquire Land/i }).click();
  await page.getByRole('button', { name: 'Route to SmithLink Capital' }).click();
  await expectStage(page, 'Finance Project', 'UNDERWRITING DRIVERS');

  await expect(page.getByLabel('Exit strategy')).toHaveValue('rent');
  await expect(
    page.locator('.metric').filter({ hasText: 'Total project cost' }).locator('.metric-value'),
  ).toHaveText('$3.50M');
  await expect(
    page.locator('.metric').filter({ hasText: 'Stabilized DSCR' }).locator('.metric-value'),
  ).toHaveText('1.22×');

  await page.getByLabel('Hard cost per unit $').fill('200000');
  await page.getByLabel('Monthly rent per unit $').fill('2000');
  await expect(
    page.locator('.metric').filter({ hasText: 'Total project cost' }).locator('.metric-value'),
  ).toHaveText('$4.01M');
  await expect(
    page.locator('.metric').filter({ hasText: 'Stabilized value' }).locator('.metric-value'),
  ).toHaveText('$3.36M');

  await page.getByRole('button', { name: 'Fund & break ground' }).click();
  await expectStage(page, 'Develop Infrastructure', 'SITE WORK · HORIZONTAL');
  await page.getByRole('button', { name: 'Release lots to Cannon Mills' }).click();
  await expectStage(page, 'Build Homes', 'VERTICAL CONSTRUCTION');
  await page.getByRole('button', { name: 'Deliver units to market' }).click();
  await expectStage(page, 'Sell or Rent', 'Build-to-rent stabilization');
  await expect(page.getByText('$2,000 / mo', { exact: true })).toBeVisible();
  await expect(page.getByText('$336,000', { exact: true })).toBeVisible();
  await expect(page.getByText('$218,400', { exact: true })).toBeVisible();
  await expect(page.getByText('$3.36M', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('STABILIZED DSCR', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Transfer to Property Management' }).click();
  await expectStage(page, 'Manage Assets', 'OPERATING FEEDBACK');
  await page.getByRole('button', { name: 'Roll profits up to Holdings' }).click();
  await expectStage(page, 'Reinvest Profits', 'Profits return to SmithLink Holdings');

  await page.getByRole('button', { name: /4\. Finance Project/i }).click();
  await expect(page.getByLabel('Hard cost per unit $')).toHaveValue('200000');
  await page.getByRole('button', { name: /9\. Reinvest Profits/i }).click();
  await page.getByRole('button', { name: /Deploy .* into the next deal/i }).click();

  await expect(page.locator('.topbar-title')).toHaveText('Find Land');
  await expect(page.locator('.cycle-number')).toHaveText('02');
  await expect(page.locator('.deal-chip')).toHaveCount(0);
  await expect(page.getByText('Select or enter a parcel to begin.')).toBeVisible();
  await expect(page.getByRole('button', { name: /2\. Analyze with AI/i })).toBeDisabled();
  await expectNoBrokenValues(page);

  expect(browserErrors).toEqual([]);
});

test('shows correct sell metrics and can switch between sell and rent underwriting', async ({ page }) => {
  const browserErrors = watchBrowserErrors(page);
  await selectParcelAndAnalyze(page, 'Saunders St. Infill');
  await page.getByRole('button', { name: 'Package for acquisition' }).click();
  await page.getByRole('button', { name: 'Route to SmithLink Capital' }).click();

  await expect(page.getByLabel('Exit strategy')).toHaveValue('sell');
  await expect(page.getByText('Gross sell-out', { exact: true })).toBeVisible();
  await expect(page.getByText('Stabilized DSCR', { exact: true })).toHaveCount(0);
  await expect(
    page.locator('.metric').filter({ hasText: 'Total project cost' }).locator('.metric-value'),
  ).toHaveText('$938,200');
  await expect(
    page.locator('.metric').filter({ hasText: 'Gross sell-out' }).locator('.metric-value'),
  ).toHaveText('$980,000');
  await expect(
    page.locator('.metric').filter({ hasText: 'Projected profit' }).locator('.metric-value'),
  ).toHaveText('$41,800');

  await page.getByLabel('Hard cost per unit $').fill('180000');
  await page.getByLabel('Infrastructure $').fill('250000');
  await page.getByLabel('Sale price per unit $').fill('300000');
  await expect(
    page.locator('.metric').filter({ hasText: 'Total project cost' }).locator('.metric-value'),
  ).toHaveText('$1.19M');
  await expect(
    page.locator('.metric').filter({ hasText: 'Gross sell-out' }).locator('.metric-value'),
  ).toHaveText('$1.20M');
  await expect(
    page.locator('.metric').filter({ hasText: 'Projected profit' }).locator('.metric-value'),
  ).toHaveText('$6,500');

  await page.getByLabel('Exit strategy').selectOption('rent');
  await expect(page.getByLabel('Monthly rent per unit $')).toBeVisible();
  await expect(page.getByText('Stabilized DSCR', { exact: true })).toBeVisible();
  await page.getByLabel('Monthly rent per unit $').fill('1900');
  await expect(page.getByText('Stabilized value', { exact: true })).toBeVisible();

  await page.getByLabel('Exit strategy').selectOption('sell');
  await expect(page.getByLabel('Sale price per unit $')).toHaveValue('300000');
  await page.getByRole('button', { name: 'Fund & break ground' }).click();
  await page.getByRole('button', { name: 'Release lots to Cannon Mills' }).click();
  await page.getByRole('button', { name: 'Deliver units to market' }).click();
  await expectStage(page, 'Sell or Rent', 'For-sale absorption');
  await expect(page.getByText('Target sale price / unit', { exact: true })).toBeVisible();
  await expect(page.getByText('Projected sell-out', { exact: true })).toBeVisible();
  await expect(page.getByText('Margin on value', { exact: true }).first()).toBeVisible();
  await expectNoBrokenValues(page);

  expect(browserErrors).toEqual([]);
});

test('sanitizes invalid custom quantities and refreshes without crashing', async ({ page }) => {
  const browserErrors = watchBrowserErrors(page);
  await page.goto('/');
  await page.getByLabel('Parcel name').fill('');
  await page.getByLabel('Market').fill('');
  await page.getByLabel('Site size ac').fill('0');
  await page.getByLabel('Target units').fill('0');
  await page.getByRole('button', { name: /Analyze this parcel/i }).click();

  await expect(page.locator('.deal-chip-name')).toHaveText('Unnamed parcel');
  await expect(page.locator('.deal-chip-detail')).toContainText('Unknown market · 0.1 ac · 1 units');
  await page.getByRole('button', { name: /Generate feasibility study/i }).click();
  await expect(page.getByRole('button', { name: 'Package for acquisition' })).toBeVisible();
  await expectNoBrokenValues(page);

  await page.reload();
  await expect(page.getByText('BuildSight AI').first()).toBeVisible();
  await expect(page.locator('.topbar-title')).toHaveText('Find Land');
  for (const label of stages) {
    await expect(
      page.getByRole('button', { name: new RegExp(label, 'i') }),
    ).toBeAttached();
  }
  await expectNoBrokenValues(page);

  expect(browserErrors).toEqual([]);
});

test('keeps desktop, tablet, and mobile layouts usable without document overflow', async ({ page }) => {
  const browserErrors = watchBrowserErrors(page);
  const viewports = [
    { name: 'desktop', width: 1440, height: 900 },
    { name: 'tablet landscape', width: 1024, height: 900 },
    { name: 'tablet portrait', width: 768, height: 1024 },
    { name: 'mobile', width: 390, height: 844 },
  ];

  for (const viewport of viewports) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto('/');

    await expect(page.getByText('BuildSight AI').first()).toBeVisible();
    await expect(page.locator('.topbar-title')).toBeVisible();
    const customButton = page.getByRole('button', { name: /Analyze this parcel/i });
    await customButton.scrollIntoViewIfNeeded();
    await expect(customButton).toBeVisible();

    const layout = await page.evaluate(() => {
      const rect = (selector) => {
        const box = document.querySelector(selector).getBoundingClientRect();
        return {
          left: box.left,
          right: box.right,
          top: box.top,
          bottom: box.bottom,
          width: box.width,
          height: box.height,
        };
      };
      return {
        overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        sidebar: rect('.sidebar'),
        workspace: rect('.workspace'),
        canvas: rect('.stage-canvas'),
        rail: rect('.right-rail'),
      };
    });

    expect(layout.overflow, `${viewport.name} horizontal overflow`).toBeLessThanOrEqual(1);
    expect(layout.sidebar.width).toBeGreaterThan(0);
    expect(layout.canvas.width).toBeGreaterThan(0);
    expect(layout.rail.width).toBeGreaterThan(0);
    if (viewport.width > 880) {
      expect(layout.sidebar.right).toBeLessThanOrEqual(layout.workspace.left + 1);
      expect(layout.canvas.right).toBeLessThanOrEqual(layout.rail.left + 1);
    } else {
      expect(layout.sidebar.bottom).toBeLessThanOrEqual(layout.workspace.top + 1);
      expect(layout.canvas.bottom).toBeLessThanOrEqual(layout.rail.top + 1);
    }
  }

  expect(browserErrors).toEqual([]);
});
