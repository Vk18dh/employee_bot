// Runtime configuration for the Employee Policy AI Assistant frontend.
// Local development (same-origin): keep "/api/v1".
// Separate Azure App Service deployment: change to your backend App Service URL, e.g.:
// API_BASE_URL: "https://<your-backend-app>.azurewebsites.net/api/v1"
window.APP_CONFIG = {
  API_BASE_URL: "/api/v1",
};
