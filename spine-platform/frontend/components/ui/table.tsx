"use client";

import * as React from "react";

import { cn } from "@/lib/utils";

const PAN_START_DISTANCE = 5;
const PAN_IGNORED_TARGETS =
  'button, a, input, textarea, select, label, summary, [role="button"], [role="checkbox"], [role="combobox"], [role="switch"], [contenteditable="true"]';

function useDragToPan(enabled: boolean) {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const [pannable, setPannable] = React.useState(false);

  React.useEffect(() => {
    const container = containerRef.current;
    if (!container || !enabled) return;

    const measure = () =>
      setPannable(container.scrollWidth > container.clientWidth + 1);
    measure();
    const observer =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(measure);
    observer?.observe(container);
    if (container.firstElementChild)
      observer?.observe(container.firstElementChild);

    const handlePointerDown = (down: PointerEvent) => {
      if (down.pointerType !== "mouse" || down.button !== 0) return;
      if (container.scrollWidth <= container.clientWidth + 1) return;
      if ((down.target as Element | null)?.closest(PAN_IGNORED_TARGETS)) return;

      const startX = down.clientX;
      const startY = down.clientY;
      const startLeft = container.scrollLeft;
      const startTop = container.scrollTop;
      let panning = false;

      const handleMove = (move: PointerEvent) => {
        const dx = move.clientX - startX;
        const dy = move.clientY - startY;
        if (!panning) {
          if (Math.abs(dx) < PAN_START_DISTANCE || Math.abs(dx) < Math.abs(dy))
            return;
          panning = true;
          container.dataset.panning = "true";
          window.getSelection()?.removeAllRanges();
        }
        move.preventDefault();
        container.scrollLeft = startLeft - dx;
        container.scrollTop = startTop - dy;
      };

      const swallowClick = (click: MouseEvent) => {
        click.preventDefault();
        click.stopPropagation();
      };

      const handleUp = () => {
        document.removeEventListener("pointermove", handleMove);
        document.removeEventListener("pointerup", handleUp);
        document.removeEventListener("pointercancel", handleUp);
        if (!panning) return;
        delete container.dataset.panning;
        document.addEventListener("click", swallowClick, {
          capture: true,
          once: true,
        });
        window.setTimeout(
          () => document.removeEventListener("click", swallowClick, true),
          0,
        );
      };

      document.addEventListener("pointermove", handleMove);
      document.addEventListener("pointerup", handleUp);
      document.addEventListener("pointercancel", handleUp);
    };

    container.addEventListener("pointerdown", handlePointerDown);
    return () => {
      observer?.disconnect();
      container.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [enabled]);

  return { containerRef, pannable: enabled && pannable };
}

const Table = React.forwardRef<
  HTMLTableElement,
  React.HTMLAttributes<HTMLTableElement> & {
    containerClassName?: string;
    dragToPan?: boolean;
  }
>(({ className, containerClassName, dragToPan = false, ...props }, ref) => {
  const { containerRef, pannable } = useDragToPan(dragToPan);
  return (
    <div
      ref={containerRef}
      data-pannable={pannable || undefined}
      className={cn(
        "relative w-full overflow-auto",
        dragToPan &&
          "scrollbar-table data-[pannable]:cursor-grab data-[panning]:cursor-grabbing data-[panning]:select-none",
        containerClassName,
      )}
    >
      <table
        ref={ref}
        className={cn("w-full caption-bottom text-sm", className)}
        {...props}
      />
    </div>
  );
});
Table.displayName = "Table";

const TableHeader = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <thead ref={ref} className={cn("[&_tr]:border-b", className)} {...props} />
));
TableHeader.displayName = "TableHeader";

const TableBody = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <tbody
    ref={ref}
    className={cn("[&_tr:last-child]:border-0", className)}
    {...props}
  />
));
TableBody.displayName = "TableBody";

const TableFooter = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <tfoot
    ref={ref}
    className={cn(
      "border-t bg-muted/50 font-medium [&>tr]:last:border-b-0",
      className,
    )}
    {...props}
  />
));
TableFooter.displayName = "TableFooter";

const TableRow = React.forwardRef<
  HTMLTableRowElement,
  React.HTMLAttributes<HTMLTableRowElement>
>(({ className, ...props }, ref) => (
  <tr
    ref={ref}
    className={cn(
      "border-b transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted",
      className,
    )}
    {...props}
  />
));
TableRow.displayName = "TableRow";

const TableHead = React.forwardRef<
  HTMLTableCellElement,
  React.ThHTMLAttributes<HTMLTableCellElement>
>(({ className, ...props }, ref) => (
  <th
    ref={ref}
    className={cn(
      "h-12 px-4 text-left align-middle font-medium text-muted-foreground [&:has([role=checkbox])]:pr-0",
      className,
    )}
    {...props}
  />
));
TableHead.displayName = "TableHead";

const TableCell = React.forwardRef<
  HTMLTableCellElement,
  React.TdHTMLAttributes<HTMLTableCellElement>
>(({ className, ...props }, ref) => (
  <td
    ref={ref}
    className={cn("p-4 align-middle [&:has([role=checkbox])]:pr-0", className)}
    {...props}
  />
));
TableCell.displayName = "TableCell";

const TableCaption = React.forwardRef<
  HTMLTableCaptionElement,
  React.HTMLAttributes<HTMLTableCaptionElement>
>(({ className, ...props }, ref) => (
  <caption
    ref={ref}
    className={cn("mt-4 text-sm text-muted-foreground", className)}
    {...props}
  />
));
TableCaption.displayName = "TableCaption";

export {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableHead,
  TableRow,
  TableCell,
  TableCaption,
};
