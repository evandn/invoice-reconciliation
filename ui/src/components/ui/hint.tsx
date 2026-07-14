// One styled tooltip used everywhere, replacing slow/unstyled native `title=`.
// Wraps Base UI Tooltip: by default the trigger is an inline span, but pass
// `render` (e.g. an existing <button/>) to make that element itself the
// trigger so no extra wrapper is introduced.
import * as React from "react";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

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
    <Tooltip>
      <TooltipTrigger render={render ?? <span className="inline-flex items-center" />}>
        {children}
      </TooltipTrigger>
      <TooltipContent side={side}>{tip}</TooltipContent>
    </Tooltip>
  );
}
