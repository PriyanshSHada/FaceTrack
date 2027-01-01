import { expect, test } from '@playwright/test';

test('continues to the next video after a batch item fails', async ({ page }) => {
  const videoIds = [81001, 81002];
  const referenceTargets = [];
  const startedSearches = [];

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
      cases: [{ id: 1, name: 'Batch test case', status: 'open', video_count: 0, match_threshold: 0.45 }],
    },
  }));
  await page.route(url => url.pathname === '/api/videos' && url.searchParams.has('limit'), route => route.fulfill({
    json: { videos: [], total: 0 },
  }));
  await page.route('**/api/videos/upload', route => route.fulfill({
    json: { video_id: videoIds.shift(), filename: 'uploaded.mp4' },
  }));
  await page.route('**/api/videos/*/reference', route => {
    referenceTargets.push(new URL(route.request().url()).pathname);
    return route.fulfill({ json: { reference_id: 321, filename: 'reference.jpg' } });
  });
  await page.route('**/api/videos/*/search', route => {
    startedSearches.push(new URL(route.request().url()).pathname);
    return route.fulfill({ json: { status: 'processing_started' } });
  });
  await page.route('**/api/videos/*/status', route => {
    const videoId = Number(new URL(route.request().url()).pathname.match(/videos\/(\d+)\/status/)?.[1]);
    const result = videoId === 81001
      ? { status: 'failed', error_message: 'Synthetic processing failure', progress_pct: 0 }
      : {
          status: 'done',
          case_name: 'Batch test case',
          progress_pct: 100,
          faces_detected: 0,
          faces_rejected: 0,
          case_match_threshold: 0.45,
        };
    return route.fulfill({ json: result });
  });
  await page.route('**/api/videos/*/matches', route => route.fulfill({
    json: { matches: [] },
  }));

  await page.goto('/');
  await page.getByRole('button', { name: /Face Search/ }).click();
  await page.locator('select').first().selectOption('1');
  await page.locator('#video-files-input').setInputFiles([
    { name: 'first.mp4', mimeType: 'video/mp4', buffer: Buffer.from('video-one') },
    { name: 'second.mp4', mimeType: 'video/mp4', buffer: Buffer.from('video-two') },
  ]);
  await page.getByRole('button', { name: 'Upload 2 Videos' }).click();
  await page.getByRole('button', { name: /Start Search/ }).waitFor();
  await page.locator('input[type=file]').setInputFiles({
    name: 'reference.jpg',
    mimeType: 'image/jpeg',
    buffer: Buffer.from('reference-image'),
  });
  await page.getByRole('button', { name: /Start Search/ }).click();

  const queue = page.locator('.panel').filter({ hasText: 'Batch Queue' });
  await expect(queue.getByText('failed', { exact: true })).toBeVisible();
  await expect(queue.getByText('done', { exact: true })).toBeVisible();
  await expect(queue).toContainText('Synthetic processing failure');
  expect(referenceTargets).toEqual([
    '/api/videos/81001/reference',
    '/api/videos/81002/reference',
  ]);
  expect(startedSearches).toEqual([
    '/api/videos/81001/search',
    '/api/videos/81002/search',
  ]);
});
