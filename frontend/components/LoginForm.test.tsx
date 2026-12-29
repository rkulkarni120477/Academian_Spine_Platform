import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/components/LoginForm";

describe("LoginForm", () => {
  it("renders labelled tenant, email and password fields", () => {
    render(<LoginForm defaultTenant="acme" onSubmit={vi.fn()} />);

    expect(screen.getByLabelText("Tenant slug")).toHaveValue("acme");
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
  });

  it("submits the credentials and clears the password afterwards", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<LoginForm defaultTenant="acme" onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Email"), "a@example.com");
    await user.type(screen.getByLabelText("Password"), "pw");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(onSubmit).toHaveBeenCalledWith("acme", "a@example.com", "pw");
    await waitFor(() => expect(screen.getByLabelText("Password")).toHaveValue(""));
  });

  it("shows a text error alert when sign-in fails", async () => {
    const onSubmit = vi.fn().mockRejectedValue(new Error("invalid credentials"));
    const user = userEvent.setup();
    render(<LoginForm defaultTenant="acme" onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Email"), "a@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("invalid credentials");
  });
});
