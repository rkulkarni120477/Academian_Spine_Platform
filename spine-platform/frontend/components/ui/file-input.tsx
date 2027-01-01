"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface FileInputProps extends Omit<
  React.InputHTMLAttributes<HTMLInputElement>,
  "type" | "id" | "className"
> {
  id?: string;
  className?: string;
  buttonLabel?: string;
  placeholder?: string;
}

const FileInput = React.forwardRef<HTMLInputElement, FileInputProps>(
  (
    {
      id,
      className,
      disabled,
      onChange,
      buttonLabel = "Choose File",
      placeholder = "No file chosen",
      "aria-labelledby": labelledBy,
      "aria-describedby": describedBy,
      ...props
    },
    ref,
  ) => {
    const inputRef = React.useRef<HTMLInputElement>(null);
    React.useImperativeHandle(ref, () => inputRef.current as HTMLInputElement);
    const generatedId = React.useId();
    const buttonId = id ?? `${generatedId}-button`;
    const nameId = `${generatedId}-name`;
    const [fileName, setFileName] = React.useState<string | null>(null);

    return (
      <div className={cn("flex min-w-0 items-center gap-3", className)}>
        <input
          ref={inputRef}
          type="file"
          tabIndex={-1}
          aria-hidden="true"
          className="sr-only"
          disabled={disabled}
          onChange={(event) => {
            setFileName(event.target.files?.[0]?.name ?? null);
            onChange?.(event);
          }}
          {...props}
        />
        <Button
          type="button"
          variant="secondary"
          size="sm"
          id={buttonId}
          className="shrink-0"
          disabled={disabled}
          aria-labelledby={labelledBy ? `${labelledBy} ${buttonId}` : undefined}
          aria-describedby={[nameId, describedBy].filter(Boolean).join(" ")}
          onClick={() => inputRef.current?.click()}
        >
          {buttonLabel}
        </Button>
        <span
          id={nameId}
          className={cn(
            "min-w-0 cursor-default select-none truncate text-sm",
            fileName ? "text-foreground" : "text-muted-foreground",
            disabled && "opacity-50",
          )}
          title={fileName ?? undefined}
        >
          {fileName ?? placeholder}
        </span>
      </div>
    );
  },
);
FileInput.displayName = "FileInput";

export { FileInput };
