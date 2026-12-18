import React, { useEffect, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface SelectOption<T extends string> {
  value: T;
  label: string;
  sublabel?: string;
}

interface SelectMenuProps<T extends string> {
  label: string;
  value: T;
  options: SelectOption<T>[];
  onChange: (value: T) => void;
  direction?: "up" | "down";
  fullWidth?: boolean;
}

export function SelectMenu<T extends string>({
  label,
  value,
  options,
  onChange,
  direction = "up",
  fullWidth = true,
}: SelectMenuProps<T>) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const selected = options.find((o) => o.value === value) ?? options[0];

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, []);

  return (
    <div ref={rootRef} className={`relative ${fullWidth ? "w-full" : ""}`}>
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label}
        onClick={() => setOpen((v) => !v)}
        className={`flex cursor-pointer items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 text-left text-xs transition-colors ${
          fullWidth ? "w-full" : ""
        } ${
          open
            ? "border-[#111315] bg-white text-[#111315]"
            : "border-zinc-200 bg-white text-[#111315] hover:border-zinc-400"
        }`}
      >
        <div className="min-w-0 truncate">
          <span className="mr-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
            {label}
          </span>
          <span className="font-semibold text-[#111315]">{selected.label}</span>
        </div>
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-zinc-500 transition-transform duration-150 ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {open && (
        <div
          role="listbox"
          className={`absolute left-0 z-50 w-full min-w-[235px] overflow-hidden rounded-lg border border-zinc-300 bg-white p-1 shadow-[0_14px_30px_-8px_rgba(17,19,21,0.2)] ${
            direction === "up" ? "bottom-full mb-1.5" : "top-full mt-1.5"
          }`}
        >
          {options.map((opt) => {
            const active = opt.value === value;
            return (
              <button
                key={opt.value}
                type="button"
                role="option"
                aria-selected={active}
                onClick={() => {
                  onChange(opt.value);
                  setOpen(false);
                }}
                className={`flex w-full cursor-pointer items-start justify-between gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors ${
                  active ? "bg-[#111315] text-white" : "text-[#111315] hover:bg-zinc-100"
                }`}
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold">{opt.label}</div>
                  {opt.sublabel && (
                    <div
                      className={`mt-0.5 truncate font-mono text-[10px] ${
                        active ? "text-zinc-300" : "text-zinc-500"
                      }`}
                    >
                      {opt.sublabel}
                    </div>
                  )}
                </div>
                {active && <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
