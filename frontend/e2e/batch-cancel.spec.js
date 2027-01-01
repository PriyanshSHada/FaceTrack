import { expect, test } from '@playwright/test';

test('cancelling a batch skips videos that have not started', async ({ page }) => {
  const videoIds = [82001, 82002];
  let cancelled = false;

  await page.addInitScript(() => {
    window.WebSocket = class {
      constructor() {
        queueMicrotask(() => this.onerror?.(new Event('error')));
      }
      close() {}
    };
  });

  await page.route('**/api/cases', route => route.fulfill({
    json: {
      cases: [{ id: 1, name: 'Cancel test case', status: 'open', video_count: 0, match_threshold: 0.45 }],
    },
  }));
  await page.route(url => url.pathname === '/api/videos' && url.searchParams.has('limit'), route => route.fulfill({
    json: { videos: [], total: 0 },
  }));
  await page.route('**/api/videos/upload', route => route.fulfill({
    json: { video_id: videoIds.shift(), filename: 'queued.mp4' },
  }));
  await page.route('**/api/videos/*/reference', route => route.fulfill({
    json: { reference_id: 654, filename: 'reference.jpg' },
  }));
  await page.route('**/api/videos/*/search', route => route.fulfill({
    json: { status: 'processing_started' },
  }));
  await page.route('**/api/videos/*/status', route => route.fulfill({
    json: cancelled ? { status: 'cancelled' } : { status: 'processing', progress_pct: 10 },
  }));
  await page.route('**/api/videos/*/cancel', route => {
    cancelled = true;
    return route.fulfill({ json: { status: 'cancel_requested' } });
  });

  await page.goto('/');
  await page.getByRole('button', { name: /Face Search/ }).click();
  await page.locator('select').first().selectOption('1');
  await page.locator('#video-files-input').setInputFiles([
    { name: 'current.mp4', mimeType: 'video/mp4', buffer: Buffer.from('current-video') },
    { name: 'pending.mp4', mimeType: 'video/mp4', buffer: Buffer.from('pending-video') },
  ]);
  await page.getByRole('button', { name: 'Upload 2 Videos' }).click();
  await page.getByRole('button', { name: /Start Search/ }).waitFor();
  await page.locator('input[type=file]').setInputFiles({
    name: 'reference.jpg',
    mimeType: 'image/jpeg',
    buffer: Buffer.from('reference-image'),
  });
  await page.getByRole('button', { name: /Start Search/ }).click();
  await page.getByRole('button', { name: /Cancel/ }).click();
  await expect(page.getByRole('button', { name: 'Stopping…' })).toBeDisabled();

  const queue = page.locator('.panel').filter({ hasText: 'Batch Queue' });
  await expect(queue.getByText('cancelled', { exact: true })).toBeVisible();
  await expect(queue.getByText('skipped', { exact: true })).toBeVisible();
  await expect(page.getByText('Batch search cancelled')).toBeVisible();
});
