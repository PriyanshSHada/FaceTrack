import { expect, test } from '@playwright/test';

test('opens the offline workspace and supports keyboard navigation', async ({ page }) => {
  await page.route('**/api/cases', route => route.fulfill({
    json: { cases: [] },
  }));
  await page.route(url => url.pathname === '/api/videos' && url.searchParams.get('limit') === '8', route => route.fulfill({
    json: { videos: [], total: 0 },
  }));

  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Welcome to FaceTrack' })).toBeVisible();
  await expect(page.getByText('Offline · This PC')).toBeVisible();
  await expect(page.getByText('Sign in')).toHaveCount(0);

  await page.getByRole('button', { name: /Face Search/ }).click();
  await expect(page).toHaveTitle('Face Search — FaceTrack');
  await expect(page.getByText('Video Files', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: /Cases/ }).click();
  await expect(page).toHaveTitle('Cases — FaceTrack');
  const nameInput = page.getByPlaceholder('New case name…');
  await nameInput.fill('Keyboard shortcut guard');
  await nameInput.evaluate(element => element.dispatchEvent(new KeyboardEvent('keydown', {
    key: '1',
    ctrlKey: true,
    bubbles: true,
    cancelable: true,
  })));
  await expect(page).toHaveTitle('Cases — FaceTrack');

  await page.evaluate(() => window.dispatchEvent(new KeyboardEvent('keydown', {
    key: '1',
    ctrlKey: true,
    bubbles: true,
    cancelable: true,
  })));
  await expect(page).toHaveTitle('Home — FaceTrack');
});
