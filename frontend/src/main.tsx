import React, { Component } from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";

interface RootErrorState {
  error: Error | null;
}

class RootErrorBoundary extends Component<{ children: React.ReactNode }, RootErrorState> {
  state: RootErrorState = { error: null };
  static getDerivedStateFromError(error: Error): RootErrorState {
    return { error };
  }
  render() {
    if (this.state.error) {
      return (
        <div className="min-h-screen flex items-center justify-center p-6 bg-[#F8FAFC] text-[#091C26]">
          <div className="max-w-md rounded-3xl border border-[#D5DFE5] bg-white p-6 space-y-3 shadow-sm">
            <h1 className="font-display text-lg font-bold">Unable to render interface</h1>
            <p className="text-xs text-[#425864]">{this.state.error.message}</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="rounded-full bg-[#091C26] text-white px-5 py-2 text-xs font-semibold"
            >
              Reload Page
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <RootErrorBoundary>
      <App />
    </RootErrorBoundary>
  </React.StrictMode>
);
