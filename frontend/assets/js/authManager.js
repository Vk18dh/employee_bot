const MSAL_CDN_URL = "https://alcdn.msauth.net/browser/2.39.0/js/msal-browser.min.js";

let msalLoadPromise = null;

function loadMsalScript() {
  if (window.msal?.PublicClientApplication) {
    return Promise.resolve();
  }
  if (!msalLoadPromise) {
    msalLoadPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = MSAL_CDN_URL;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error("Failed to load Microsoft Sign-In library."));
      document.head.appendChild(script);
    });
  }
  return msalLoadPromise;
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
      await loadMsalScript();

      this.msalApp = new window.msal.PublicClientApplication({
        auth: {
          clientId: data.client_id,
          authority: `https://login.microsoftonline.com/${data.tenant_id}`,
          redirectUri: window.location.origin,
        },
        cache: {
          cacheLocation: "sessionStorage",
          storeAuthStateInCookie: false,
        },
      });

      const redirectResult = await this.msalApp.handleRedirectPromise();
      if (redirectResult?.account) {
        this.account = redirectResult.account;
      } else {
        const accounts = this.msalApp.getAllAccounts();
        this.account = accounts.length > 0 ? accounts[0] : null;
      }
      this.enabled = true;
      return true;
    } catch {
      this.enabled = false;
      return false;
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
    if (!this.enabled || !this.msalApp) {
      return null;
    }
    try {
      const result = await this.msalApp.loginPopup({ scopes: this._scopes() });
      this.account = result.account;
      return this.account;
    } catch (err) {
      if (err?.errorCode === "popup_window_error" || err?.errorCode === "empty_window_error") {
        await this.msalApp.loginRedirect({ scopes: this._scopes() });
        return null;
      }
      throw err;
    }
  }

  async signOut() {
    if (!this.enabled || !this.msalApp || !this.account) {
      return;
    }
    const current = this.account;
    this.account = null;
    await this.msalApp.logoutPopup({ account: current });
  }

  async getAccessToken() {
    if (!this.enabled || !this.msalApp) {
      return null;
    }
    if (!this.account) {
      await this.signIn();
    }
    if (!this.account) {
      return null;
    }
    const request = { scopes: this._scopes(), account: this.account };
    try {
      const tokenResp = await this.msalApp.acquireTokenSilent(request);
      return tokenResp.accessToken;
    } catch {
      const tokenResp = await this.msalApp.acquireTokenPopup(request);
      this.account = tokenResp.account;
      return tokenResp.accessToken;
    }
  }
}
