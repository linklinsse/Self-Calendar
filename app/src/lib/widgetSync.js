import { registerPlugin, Capacitor } from '@capacitor/core';
import { currentUser } from './stores/index.js';
import { activeThemeId, resolveTheme } from './themes/index.js';
import { getToken } from './services/api.js';
import { fetchRefreshToken } from './services/auth.service.js';
import { API_BASE_URL, LOCALE, FIRST_DAY_OF_WEEK } from './config.js';

const WidgetBridge = registerPlugin('WidgetBridge');

/**
 * Keeps the native Android home-screen widget in sync with the app's
 * *theme* and *credentials* only. Events are deliberately NOT pushed from
 * here — the widget used to mirror the app's `visibleEvents` store, which
 * is scoped to whatever view is currently open (e.g. narrows to a single
 * day in Day view), so switching views in the app made the widget appear
 * to "lose" events. The widget now fetches its own events straight from
 * the API on its own schedule (see WidgetDataFetcher.kt), independent of
 * anything happening in the app's UI.
 */
/**
 * Push the current token (or an empty one, meaning signed out) to the widget.
 *
 * Exported because the widget holds its *own* copy of the JWT and has no way
 * to notice that the app's has changed. Anything that replaces the token
 * without going through a `currentUser` transition — a password change, a
 * silent refresh — has to call this or the widget keeps using a dead token
 * and silently shows stale data.
 */
export async function syncWidgetAuth() {
  if (!Capacitor.isNativePlatform()) return;

  const token = getToken() ?? '';
  // Only worth minting one when there is a session to mint it for, and only
  // on native — the widget is the sole consumer.
  const refreshToken = token ? (await fetchRefreshToken()) ?? '' : '';

  try {
    await WidgetBridge.updateAuth({
      token,
      refreshToken,
      apiBaseUrl: API_BASE_URL,
    });
  } catch {
    // not on native or plugin not ready yet — ignore
  }
}

/**
 * Tell the widget the user signed out: it drops its tokens and its cached
 * events, so a signed-out account's schedule doesn't stay on the home screen.
 *
 * Called from logoutUser() only — i.e. an explicit sign-out, or a 401 the
 * refresh token could not recover from. Deliberately NOT driven by
 * `currentUser` being null: that is also the state of every app launch
 * before restoreSession() finishes, and of a launch with no network (the
 * session can't be checked, so no user is set). Clearing the widget there
 * wiped its token and cache every time the app was opened offline, leaving
 * it empty — and unable to refetch even once the network came back.
 */
export async function clearWidgetAuth() {
  if (!Capacitor.isNativePlatform()) return;
  try {
    await WidgetBridge.updateAuth({ token: '', refreshToken: '', apiBaseUrl: API_BASE_URL });
  } catch {
    // not on native or plugin not ready yet — ignore
  }
}

export function initWidgetSync() {
  if (!Capacitor.isNativePlatform()) return;

  // LOCALE/FIRST_DAY_OF_WEEK are fixed for this build/deployment (see
  // config.js), not per-user, so a one-shot push on startup is enough —
  // unlike theme/auth there's no store to subscribe to.
  WidgetBridge.updateLocale({ locale: LOCALE, firstDayOfWeek: FIRST_DAY_OF_WEEK }).catch(() => {
    // not on native or plugin not ready yet — ignore
  });

  activeThemeId.subscribe(async (id) => {
    const theme = resolveTheme(id);
    const payload = {
      bg:        theme.bgSurface,
      text:      theme.text1,
      textMuted: theme.text2,
      accent:    theme.accent,
    };

    try {
      await WidgetBridge.updateTheme({ theme: JSON.stringify(payload) });
    } catch (e) {
      // not on native or plugin not ready yet — ignore
    }
  });

  // Only pushes a signed-in session. A null user is not a sign-out (see
  // clearWidgetAuth): the store starts out null on every launch, and stays
  // null when the app is opened offline.
  currentUser.subscribe(async (user) => {
    if (user) await syncWidgetAuth();
  });
}
