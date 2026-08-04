import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import App from "./App.jsx";
import { IS_STAGING_REVIEW } from "./deploymentEnvironment.js";
import "./index.css";

const router = createBrowserRouter([
  {
    path: "*",
    element: <App />,
  },
]);

function AiStatusLine() {
  const [aiEnabled, setAiEnabled] = useState(null);

  useEffect(() => {
    let cancelled = false;
    fetch("/api/auth/session/", { credentials: "include" })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        if (!cancelled) setAiEnabled(Boolean(data?.ai_analysis_enabled));
      })
      .catch(() => {
        if (!cancelled) setAiEnabled(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (aiEnabled === null) return null;
  return (
    <span>
      {aiEnabled
        ? "REAL AI ANALYSIS ENABLED · EMAIL DELIVERY DISABLED"
        : "PAID AI + EMAIL DELIVERY DISABLED"}
    </span>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    {IS_STAGING_REVIEW && (
      <div
        className="staging-review-banner ui"
        role="status"
        aria-label="Staging review environment"
      >
        <strong>STAGING REVIEW</strong>
        <span>SYNTHETIC DATA ONLY</span>
        <AiStatusLine />
      </div>
    )}
    <RouterProvider router={router} />
  </StrictMode>,
);
