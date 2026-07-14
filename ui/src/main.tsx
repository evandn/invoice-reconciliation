import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Toaster } from "@/components/ui/sonner";
import { ErrorBoundary } from "./ErrorBoundary";
import { router } from "./router";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 5_000 },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        {/* Tooltip timing lives per-Hint (see components/ui/hint.tsx): each Hint
            owns an isolated provider so tooltips never hand off instantly
            between adjacent triggers. */}
        <RouterProvider router={router} />
        <Toaster position="bottom-left" richColors />
      </QueryClientProvider>
    </ErrorBoundary>
  </StrictMode>,
);
