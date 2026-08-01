import { useOutletContext } from "react-router-dom";

export function useCostControlContext() {
  const context = useOutletContext();
  if (!context?.session || !context?.capabilities) {
    throw new Error("useCostControl must be used inside CostControlRoutes.");
  }
  return context;
}
