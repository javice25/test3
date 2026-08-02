import { StrictMode } from "react";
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
        <span>PAID AI + EMAIL DELIVERY DISABLED</span>
      </div>
    )}
    <RouterProvider router={router} />
  </StrictMode>,
);
