import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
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
        {/* delay: native-title-like pause before opening. timeout=0 disables
            Base UI's "instant reopen" grouping, so sweeping across the many
            per-cell tooltips no longer flashes them one after another. */}
        <TooltipProvider delay={600} closeDelay={0} timeout={0}>
          <RouterProvider router={router} />
        </TooltipProvider>
        <Toaster position="bottom-left" richColors />
      </QueryClientProvider>
    </ErrorBoundary>
  </StrictMode>,
);
