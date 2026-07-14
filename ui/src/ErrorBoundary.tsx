// Top-level guard: a render-time throw on a surprising payload shape would
// otherwise blank the whole single-view app. This catches it and offers a
// reload instead of a white screen.
import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Unhandled UI error:", error, info);
  }

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return (
      <div className="grid h-dvh place-items-center bg-background p-6 text-center">
        <div className="max-w-md">
          <h1 className="text-lg font-semibold text-foreground">
            Something went wrong
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            The review app hit an unexpected error and stopped. Reloading usually
            clears it; your uploaded batches are safe.
          </p>
          <pre className="mt-3 max-h-32 overflow-auto rounded bg-muted p-2 text-left text-xs text-muted-foreground">
            {this.state.error.message}
          </pre>
          <button
            className="mt-4 rounded-md bg-foreground px-4 py-2 text-sm font-medium text-background hover:opacity-90"
            onClick={() => window.location.reload()}
          >
            Reload
          </button>
        </div>
      </div>
    );
  }
}
