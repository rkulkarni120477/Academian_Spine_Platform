"use client";

import { Fragment } from "react";
import { AppLink } from "@/components/app-link";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Skeleton } from "@/components/ui/skeleton";

export interface PageHeaderCrumb {
  label: string;
  href?: string;
}

interface PageHeaderProps {
  title: string;
  titleAdornment?: React.ReactNode;
  subtitle?: string;
  subtitleLoading?: boolean;
  breadcrumbs?: PageHeaderCrumb[];
  actions?: React.ReactNode;
}

function withHomePrefix(breadcrumbs: PageHeaderCrumb[]): PageHeaderCrumb[] {
  if (breadcrumbs.length === 0) return breadcrumbs;
  if (breadcrumbs[0].label === "Home") return breadcrumbs;
  return [{ label: "Home", href: "/" }, ...breadcrumbs];
}

export function PageHeader({
  title,
  titleAdornment,
  subtitle,
  subtitleLoading = false,
  breadcrumbs = [],
  actions,
}: PageHeaderProps) {
  const crumbs = withHomePrefix(breadcrumbs);

  return (
    <div className="border-b bg-card px-6 py-4" data-testid="page-header">
      {crumbs.length > 0 && (
        <Breadcrumb>
          <BreadcrumbList>
            {crumbs.map((crumb, i) => {
              const isLast = i === crumbs.length - 1;
              return (
                <Fragment key={`${crumb.label}-${i}`}>
                  <BreadcrumbItem>
                    {isLast || !crumb.href ? (
                      <BreadcrumbPage>{crumb.label}</BreadcrumbPage>
                    ) : (
                      <BreadcrumbLink asChild>
                        <AppLink
                          href={crumb.href}
                          className="inline-flex min-h-6 items-center"
                        >
                          {crumb.label}
                        </AppLink>
                      </BreadcrumbLink>
                    )}
                  </BreadcrumbItem>
                  {!isLast && <BreadcrumbSeparator />}
                </Fragment>
              );
            })}
          </BreadcrumbList>
        </Breadcrumb>
      )}
      <div
        className={`${crumbs.length > 0 ? "mt-3 " : ""}flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-4`}
      >
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-foreground tracking-tight">
              {title}
            </h1>
            {titleAdornment}
          </div>
          {subtitleLoading ? (
            <Skeleton className="mt-0.5 h-5 w-48" />
          ) : (
            subtitle && (
              <p className="text-sm text-muted-foreground mt-0.5">{subtitle}</p>
            )
          )}
        </div>
        {actions && (
          <div className="flex items-center gap-2 shrink-0">{actions}</div>
        )}
      </div>
    </div>
  );
}
