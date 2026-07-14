// One styled tooltip used everywhere, replacing slow/unstyled native `title=`.
// Wraps Base UI Tooltip: by default the trigger is an inline span, but pass
// `render` (e.g. an existing <button/>) to make that element itself the
// trigger so no extra wrapper is introduced.
//
// Each Hint owns its OWN provider. Base UI groups tooltips that share a
// provider, so a single app-wide provider let the cursor hand a tooltip
// instantly from one trigger to the next (flashing across the many ledger
// cells). Isolating every Hint means each tooltip waits its full delay before
// opening, exactly like a native title — no instant hand-off between cells.
import * as React from "react";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

// Deliberate, native-title-like pause before a tooltip opens.
const HINT_DELAY_MS = 700;

export function Hint({
  tip,
  children,
  render,
  side,
}: {
  tip: React.ReactNode;
  children: React.ReactNode;
  render?: React.ReactElement;
  side?: "top" | "bottom" | "left" | "right";
}) {
  return (
    <TooltipProvider delay={HINT_DELAY_MS} closeDelay={0}>
      <Tooltip>
        <TooltipTrigger render={render ?? <span className="inline-flex items-center" />}>
          {children}
        </TooltipTrigger>
        <TooltipContent side={side}>{tip}</TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}
