import type { HTMLAttributes } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

type SkeletonBlockProps = HTMLAttributes<HTMLDivElement>;

const TEXT_WIDTHS = ["w-2/3", "w-full", "w-5/6", "w-1/2"];

export function TableSkeleton({
  columns,
  rows = 5,
  ...props
}: SkeletonBlockProps & { columns: number; rows?: number }) {
  return (
    <div aria-busy="true" {...props}>
      <div aria-hidden="true">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              {Array.from({ length: columns }).map((_, column) => (
                <TableHead key={column}>
                  <Skeleton className="h-4 w-full min-w-[2.5rem] max-w-[5rem]" />
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {Array.from({ length: rows }).map((_, row) => (
              <TableRow key={row} className="hover:bg-transparent">
                {Array.from({ length: columns }).map((_, column) => (
                  <TableCell key={column}>
                    <Skeleton
                      className={cn(
                        "h-5 w-full min-w-[2.5rem]",
                        column === 0 ? "max-w-[14rem]" : "max-w-[8rem]",
                      )}
                    />
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

export function SpineTableSkeleton({
  rows = 6,
  ...props
}: SkeletonBlockProps & { rows?: number }) {
  return (
    <div
      aria-busy="true"
      {...props}
      className={cn("space-y-3", props.className)}
    >
      <div className="flex flex-wrap items-center gap-2" aria-hidden="true">
        <Skeleton className="h-10 min-w-[200px] flex-1" />
        <Skeleton className="h-10 w-36" />
        <Skeleton className="h-10 w-36" />
        <Skeleton className="h-10 w-28" />
      </div>
      <TableSkeleton
        columns={7}
        rows={rows}
        className="overflow-hidden rounded-lg border bg-card"
      />
    </div>
  );
}

export function FieldGridSkeleton({
  fields,
  ...props
}: SkeletonBlockProps & { fields: number }) {
  return (
    <div aria-hidden="true" {...props}>
      {Array.from({ length: fields }).map((_, field) => (
        <div key={field} className="min-w-0">
          <Skeleton className="h-4 w-20" />
          <Skeleton className="mt-1 h-5 w-28 max-w-full" />
        </div>
      ))}
    </div>
  );
}

export function ListSkeleton({
  items = 3,
  itemClassName,
  ...props
}: SkeletonBlockProps & { items?: number; itemClassName?: string }) {
  return (
    <div
      aria-busy="true"
      {...props}
      className={cn("space-y-2", props.className)}
    >
      {Array.from({ length: items }).map((_, item) => (
        <div
          key={item}
          aria-hidden="true"
          className={cn(
            "space-y-2 rounded-lg border bg-card p-4",
            itemClassName,
          )}
        >
          <Skeleton className="h-5 w-1/3" />
          <Skeleton className="h-4 w-2/3" />
        </div>
      ))}
    </div>
  );
}

export function TextSkeleton({
  lines = 3,
  ...props
}: SkeletonBlockProps & { lines?: number }) {
  return (
    <div
      aria-busy="true"
      {...props}
      className={cn("space-y-3", props.className)}
    >
      {Array.from({ length: lines }).map((_, line) => (
        <Skeleton
          key={line}
          className={cn("h-5", TEXT_WIDTHS[line % TEXT_WIDTHS.length])}
        />
      ))}
    </div>
  );
}

export function PageSkeleton(props: SkeletonBlockProps) {
  return (
    <div aria-busy="true" {...props}>
      <div className="border-b bg-card px-6 py-4" aria-hidden="true">
        <Skeleton className="h-5 w-40" />
        <Skeleton className="mt-3 h-7 w-56" />
        <Skeleton className="mt-0.5 h-5 w-72 max-w-full" />
      </div>
      <div className="space-y-4 p-4 sm:p-6">
        <Card>
          <CardContent className="p-4">
            <FieldGridSkeleton
              fields={4}
              className="grid grid-cols-2 gap-4 md:grid-cols-4"
            />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-0">
            <TableSkeleton columns={5} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
