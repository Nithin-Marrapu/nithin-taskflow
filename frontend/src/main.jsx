// Entry point: mounts the React app into <div id="root"> in index.html.
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";
import { LiveUpdatesProvider } from "./live/LiveUpdates.jsx";
import "./styles.css";
import { installEffects } from "./utils/effects.js";
import { applyTheme, savedTheme } from "./utils/theme.js";

// Set light/dark before the first paint, so the page doesn't flash the wrong colours.
applyTheme(savedTheme());
// Click sparkles + the saved effects on/off choice.
installEffects();

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <LiveUpdatesProvider>
          <App />
        </LiveUpdatesProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
