// Runtime configuration for the Employee Policy AI Assistant frontend.
// Uses same-origin "/api/v1" during local development, and the live Azure
// Backend App Service URL when served from a separate Azure frontend host.
const isLocalHost =
  window.location.hostname === "127.0.0.1" ||
  window.location.hostname === "localhost";

window.APP_CONFIG = {
  API_BASE_URL: isLocalHost
    ? "/api/v1"
    : "https://hr-policy-apiback-1-d0ckcbccccdsbzhv.indiasouthcentral-01.azurewebsites.net/api/v1",
};
