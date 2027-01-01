"use client";

import { forwardRef, type AnchorHTMLAttributes, type MouseEvent } from "react";
import Link from "next/link";
import { isRecoveredPath, navigateToRecoveredPath } from "@/lib/app-navigation";

type AppLinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & {
  href: string;
};

export const AppLink = forwardRef<HTMLAnchorElement, AppLinkProps>(
  function AppLink({ href, onClick, target, ...props }, ref) {
    if (!isRecoveredPath(href)) {
      return (
        <Link
          ref={ref}
          href={href}
          onClick={onClick}
          target={target}
          {...props}
        />
      );
    }

    function handleClick(event: MouseEvent<HTMLAnchorElement>) {
      onClick?.(event);
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
        return;
      if (target && target !== "_self") return;
      event.preventDefault();
      navigateToRecoveredPath(href);
    }

    return (
      <a
        ref={ref}
        href={href}
        onClick={handleClick}
        target={target}
        {...props}
      />
    );
  },
);
