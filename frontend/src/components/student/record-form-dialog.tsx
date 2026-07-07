"use client";

import * as React from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

export type RecordField = {
  key: string;
  label: string;
  type: "text" | "number" | "date" | "bool" | "select";
  required?: boolean;
  boolLabels?: [string, string]; // [true, false]
  options?: { value: string; label: string }[];
};

/** Generic field-spec-driven form for a single student domain record. */
export function RecordFormDialog({
  title,
  fields,
  initial,
  onSubmit,
  onDone,
}: {
  title: string;
  fields: RecordField[];
  initial: Record<string, string>;
  onSubmit: (payload: Record<string, unknown>) => Promise<unknown>;
  onDone: () => void;
}) {
  const [v, setV] = React.useState<Record<string, string>>(initial);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const set = (k: string, val: string) => setV((s) => ({ ...s, [k]: val }));

  function build(): Record<string, unknown> | null {
    const out: Record<string, unknown> = {};
    for (const f of fields) {
      if (f.type === "bool") {
        out[f.key] = (v[f.key] ?? "true") === "true";
        continue;
      }
      const t = String(v[f.key] ?? "").trim();
      if (f.required && !t) {
        setError(`${f.label}은(는) 필수입니다.`);
        return null;
      }
      out[f.key] = f.type === "number" ? (t ? Number(t) : null) : t || null;
    }
    return out;
  }

  async function submit() {
    setError(null);
    const payload = build();
    if (!payload) return;
    setSaving(true);
    try {
      await onSubmit(payload);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "저장에 실패했습니다.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>{title}</DialogTitle>
      </DialogHeader>

      <div className="grid grid-cols-2 gap-3">
        {fields.map((f) => (
          <div key={f.key} className="grid gap-1.5">
            <Label className="text-[11px] font-semibold text-slate-500">
              {f.label}
              {f.required && " *"}
            </Label>
            {f.type === "bool" ? (
              <Select value={v[f.key] ?? "true"} onValueChange={(val) => set(f.key, val)}>
                <SelectTrigger className="h-8 text-sm"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="true" className="text-xs">{f.boolLabels?.[0] ?? "예"}</SelectItem>
                  <SelectItem value="false" className="text-xs">{f.boolLabels?.[1] ?? "아니오"}</SelectItem>
                </SelectContent>
              </Select>
            ) : f.type === "select" ? (
              <Select value={v[f.key] ?? ""} onValueChange={(val) => set(f.key, val)}>
                <SelectTrigger className="h-8 text-sm"><SelectValue placeholder="선택" /></SelectTrigger>
                <SelectContent>
                  {f.options?.map((o) => (
                    <SelectItem key={o.value} value={o.value} className="text-xs">{o.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <Input
                type={f.type === "number" ? "number" : f.type === "date" ? "date" : "text"}
                value={v[f.key] ?? ""}
                onChange={(e) => set(f.key, e.target.value)}
              />
            )}
          </div>
        ))}
      </div>

      {error && <p className="text-xs font-medium text-red">{error}</p>}

      <DialogFooter>
        <Button onClick={submit} disabled={saving}>
          {saving ? "저장 중…" : "저장"}
        </Button>
      </DialogFooter>
    </DialogContent>
  );
}
