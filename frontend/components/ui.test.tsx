import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ErrorMessage, NotYetAvailable, StatusBadge } from "@/components/ui";

describe("StatusBadge", () => {
  it("shows the human label for a version status", () => {
    render(<StatusBadge status="CHANGES_REQUESTED" />);
    expect(screen.getByText("Changes requested")).toBeInTheDocument();
  });

  it("shows a no-versions label when there is no version", () => {
    render(<StatusBadge status={null} />);
    expect(screen.getByText("No versions")).toBeInTheDocument();
  });
});

describe("ErrorMessage", () => {
  it("renders nothing without a message and an alert with one", () => {
    const { rerender, container } = render(<ErrorMessage message={null} />);
    expect(container).toBeEmptyDOMElement();

    rerender(<ErrorMessage message="forbidden" />);
    expect(screen.getByRole("alert")).toHaveTextContent("forbidden");
  });

  it("treats HTML in the message as plain text", () => {
    render(<ErrorMessage message={'<img src=x onerror="alert(1)">'} />);
    expect(screen.getByRole("alert").querySelector("img")).toBeNull();
    expect(screen.getByRole("alert")).toHaveTextContent('<img src=x onerror="alert(1)">');
  });
});

describe("NotYetAvailable", () => {
  it("states that a capability is not yet available", () => {
    render(<NotYetAvailable feature="Generate" reason="No endpoint yet." />);
    expect(screen.getByRole("region", { name: "Generate" })).toHaveTextContent(
      "Not yet available. No endpoint yet.",
    );
  });
});
