/**
 * widgetSync.test.js — the widget must only be cleared on a real sign-out.
 *
 * `currentUser` is null at every app launch and stays null when the app is
 * opened offline (the session can't be checked). Treating that as a
 * sign-out wiped the widget's token and cached events, so the home-screen
 * schedule went blank as soon as the phone lost network.
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';

const bridge = {
  updateAuth: vi.fn().mockResolvedValue(undefined),
  updateTheme: vi.fn().mockResolvedValue(undefined),
  updateLocale: vi.fn().mockResolvedValue(undefined),
};

vi.mock('@capacitor/core', () => ({
  Capacitor: { isNativePlatform: () => true },
  registerPlugin: () => bridge,
}));

vi.mock('./services/auth.service.js', () => ({
  fetchRefreshToken: vi.fn().mockResolvedValue('refresh-token'),
}));

vi.mock('./services/api.js', () => ({
  getToken: () => 'access-token',
}));

vi.mock('./themes/index.js', async () => {
  const { writable } = await import('svelte/store');
  return {
    activeThemeId: writable('blushNoir'),
    resolveTheme: () => ({ bgSurface: '#000', text1: '#fff', text2: '#ccc', accent: '#f0f' }),
  };
});

vi.mock('./stores/index.js', async () => {
  const { writable } = await import('svelte/store');
  return { currentUser: writable(null) };
});

const { currentUser } = await import('./stores/index.js');
const { initWidgetSync, clearWidgetAuth } = await import('./widgetSync.js');

const flush = () => new Promise(r => setTimeout(r, 0));

describe('widget auth sync', () => {
  beforeEach(() => {
    bridge.updateAuth.mockClear();
  });

  it('does not clear the widget when the app starts with no user (launch / offline)', async () => {
    initWidgetSync();
    await flush();
    expect(bridge.updateAuth).not.toHaveBeenCalled();
  });

  it('pushes the session once a user is set', async () => {
    currentUser.set({ id: 'u1', username: 'alice' });
    await flush();
    expect(bridge.updateAuth).toHaveBeenCalledWith(
      expect.objectContaining({ token: 'access-token', refreshToken: 'refresh-token' }),
    );
  });

  it('a user becoming null on its own does not clear the widget', async () => {
    currentUser.set(null);
    await flush();
    expect(bridge.updateAuth).not.toHaveBeenCalled();
  });

  it('clearWidgetAuth (called by logoutUser) sends an empty token', async () => {
    await clearWidgetAuth();
    expect(bridge.updateAuth).toHaveBeenCalledWith(
      expect.objectContaining({ token: '', refreshToken: '' }),
    );
  });
});
