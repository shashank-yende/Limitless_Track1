import React from "react";
import ReactDOM from "react-dom/client";
import { AuthProvider } from "@descope/react-sdk";
import App from "./App";
import "./index.css";

const projectId = import.meta.env.VITE_DESCOPE_PROJECT_ID;

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    {projectId ? (
      <AuthProvider projectId={projectId} storageType="local">
        <App />
      </AuthProvider>
    ) : (
      <div className="p-10 text-red-300">Set VITE_DESCOPE_PROJECT_ID in frontend/.env</div>
    )}
  </React.StrictMode>
);
