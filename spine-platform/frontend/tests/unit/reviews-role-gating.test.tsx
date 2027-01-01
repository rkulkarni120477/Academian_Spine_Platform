import type { ReactNode } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const identity = vi.hoisted(() => ({ role: "CREATOR" as string }));
const assigned = vi.hoisted(() => vi.fn());

vi.mock("@/components/app-shell", () => ({
  AppShell: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));
vi.mock("@/providers/identity-provider", () => ({
  useIdentity: () => ({ role: identity.role }),
}));
vi.mock("@/hooks/use-api", () => ({
  useAssignedReviews: (enabled: boolean) => assigned(enabled),
  useSpine: () => ({ data: undefined }),
}));

import ReviewsQueuePage from "@/app/reviews/page";

afterEach(() => {
  cleanup();
  assigned.mockReset();
});

describe("SME review queue role gating", () => {
  it("does not request assigned reviews for a CREATOR and says the queue is for SMEs", () => {
    identity.role = "CREATOR";
    assigned.mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: false,
    });
    render(<ReviewsQueuePage />);
    expect(assigned).toHaveBeenCalledWith(false);
    expect(screen.getByTestId("reviews-queue-not-sme")).toBeTruthy();
  });

  it("does not request assigned reviews for a VIEWER or ADMIN", () => {
    for (const role of ["VIEWER", "ADMIN"]) {
      identity.role = role;
      assigned.mockReturnValue({
        data: undefined,
        isLoading: false,
        isError: false,
      });
      render(<ReviewsQueuePage />);
      expect(assigned).toHaveBeenLastCalledWith(false);
      cleanup();
    }
  });

  it("requests and lists assigned reviews for an SME reviewer", () => {
    identity.role = "SME_REVIEWER";
    assigned.mockReturnValue({
      data: { items: [] },
      isLoading: false,
      isError: false,
    });
    render(<ReviewsQueuePage />);
    expect(assigned).toHaveBeenCalledWith(true);
    expect(screen.getByTestId("reviews-queue-empty")).toBeTruthy();
    expect(screen.queryByTestId("reviews-queue-not-sme")).toBeNull();
  });

  it("shows the error message when the assigned-review request fails", () => {
    identity.role = "SME_REVIEWER";
    assigned.mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
    });
    render(<ReviewsQueuePage />);
    expect(screen.getByTestId("reviews-queue-error").getAttribute("role")).toBe(
      "alert",
    );
  });
});
