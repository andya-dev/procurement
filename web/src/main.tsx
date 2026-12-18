import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";

// Transparent subpath support (e.g. VITE_BASE_PATH=/assesment-test/ for hosted deployment)
const BASE_PREFIX = (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");
if (BASE_PREFIX) {
  const PREFIX_RE = /^\/(api|v1|route|compare|router|uploads)\//;
  const origFetch = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    if (typeof input === "string" && PREFIX_RE.test(input)) {
      return origFetch(`${BASE_PREFIX}${input}`, init);
    }
    return origFetch(input, init);
  };
  const OrigEventSource = window.EventSource;
  if (OrigEventSource) {
    class PrefixedEventSource extends OrigEventSource {
      constructor(url: string | URL, eventSourceInitDict?: EventSourceInit) {
        const next = typeof url === "string" && PREFIX_RE.test(url) ? `${BASE_PREFIX}${url}` : url;
        super(next, eventSourceInitDict);
      }
    }
    window.EventSource = PrefixedEventSource as unknown as typeof EventSource;
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
