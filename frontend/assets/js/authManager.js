const MSAL_CDN_URLS = [
  "https://alcdn.msauth.net/browser/2.38.0/js/msal-browser.min.js",
  "https://cdn.jsdelivr.net/npm/@azure/msal-browser@2.39.0/lib/msal-browser.min.js",
];

let msalLoadPromise = null;

function loadScriptFromUrl(url) {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = url;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Failed to load ${url}`));
    document.head.appendChild(script);
  });
}

async function loadMsalScript() {
  if (window.msal?.PublicClientApplication) {
    return;
  }
  if (!msalLoadPromise) {
    msalLoadPromise = (async () => {
      for (const url of MSAL_CDN_URLS) {
        try {
          await loadScriptFromUrl(url);
          if (window.msal?.PublicClientApplication) {
            return;
          }
        } catch {
          // Try next verified CDN mirror.
        }
      }
      msalLoadPromise = null;
      throw new Error("Failed to load Microsoft Sign-In library.");
    })();
  }
  await msalLoadPromise;
}

/**
 * Manages optional Microsoft Entra ID browser sign-in via MSAL.js (OAuth2 PKCE).
 */
export class AuthManager {
  constructor(apiBase) {
    this.apiBase = apiBase;
    this.enabled = false;
    this.config = null;
    this.msalApp = null;
    this.account = null;
  }

  async _ensureMsalApp() {
    if (this.msalApp) {
      return this.msalApp;
    }
    await loadMsalScript();
    this.msalApp = new window.msal.PublicClientApplication({
      auth: {
        clientId: this.config.client_id,
        authority: `https://login.microsoftonline.com/${this.config.tenant_id}`,
        redirectUri: window.location.origin,
      },
      cache: {
        cacheLocation: "sessionStorage",
        storeAuthStateInCookie: false,
      },
    });
    return this.msalApp;
  }

  async init() {
    try {
      const response = await fetch(`${this.apiBase}/auth/config`);
      if (!response.ok) {
        return false;
      }
      const data = await response.json();
      if (!data.auth_enabled || !data.tenant_id || !data.client_id) {
        this.enabled = false;
        return false;
      }

      this.config = data;
      this.enabled = true;

      const msalApp = await this._ensureMsalApp();
      const redirectResult = await msalApp.handleRedirectPromise();
      if (redirectResult?.account) {
        this.account = redirectResult.account;
      } else {
        const accounts = msalApp.getAllAccounts();
        this.account = accounts.length > 0 ? accounts[0] : null;
      }
      return true;
    } catch {
      return this.enabled;
    }
  }

  isSignedIn() {
    return !this.enabled || Boolean(this.account);
  }

  getDisplayName() {
    if (!this.account) {
      return "Sign in";
    }
    return this.account.name || this.account.username || "Signed in";
  }

  _scopes() {
    if (this.config?.scope) {
      return [this.config.scope];
    }
    return [`api://${this.config.client_id}/access_as_user`];
  }

  async signIn() {
    if (!this.enabled) {
      return null;
    }
    const msalApp = await this._ensureMsalApp();
    try {
      const result = await msalApp.loginPopup({ scopes: this._scopes() });
      this.account = result.account;
      return this.account;
    } catch (err) {
      if (err?.errorCode === "popup_window_error" || err?.errorCode === "empty_window_error") {
        await msalApp.loginRedirect({ scopes: this._scopes() });
        return null;
      }
      throw err;
    }
  }

  async signOut() {
    if (!this.enabled || !this.account) {
      return;
    }
    const msalApp = await this._ensureMsalApp();
    const current = this.account;
    this.account = null;
    await msalApp.logoutPopup({ account: current });
  }

  async getAccessToken() {
    if (!this.enabled) {
      return null;
    }
    const msalApp = await this._ensureMsalApp();
    if (!this.account) {
      await this.signIn();
    }
    if (!this.account) {
      return null;
    }
    const request = { scopes: this._scopes(), account: this.account };
    try {
      const tokenResp = await msalApp.acquireTokenSilent(request);
      return tokenResp.accessToken;
    } catch {
      const tokenResp = await msalApp.acquireTokenPopup(request);
      this.account = tokenResp.account;
      return tokenResp.accessToken;
    }
  }
}
