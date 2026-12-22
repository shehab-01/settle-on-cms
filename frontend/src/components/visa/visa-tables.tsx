"use client";

import * as React from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { DataTable, type Column } from "@/components/common/data-table";
import { Pill } from "@/components/common/pill";
import { getVisaList, getVisaExpireList, type VisaListRow, type VisaExpireRow } from "@/data/visa";

const LIST_COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "국적" },
  { header: "비자유형" },
  { header: "체류만료일" },
];

const VISA_FILTER = ["D-2", "D-10", "E-7", "F-2"];

export function VisaListTable() {
  const [rows, setRows] = React.useState<VisaListRow[]>([]);
  const [visa, setVisa] = React.useState("all");
  const [query, setQuery] = React.useState("");

  React.useEffect(() => {
    getVisaList().then(setRows);
  }, []);

  const filtered = rows.filter((r) => {
    if (visa !== "all" && r.visa !== visa) return false;
    const q = query.trim();
    if (q && !r.id.includes(q) && !r.name.toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <>
      <div className="mb-[14px] flex flex-wrap items-center gap-[9px]">
        <Select value={visa} onValueChange={setVisa}>
          <SelectTrigger className="w-auto min-w-[120px] text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">전체 비자</SelectItem>
            {VISA_FILTER.map((v) => (
              <SelectItem key={v} value={v} className="text-xs">{v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="학번 또는 이름 검색"
          className="min-w-[170px] flex-1 text-xs"
        />
      </div>

      <DataTable
        columns={LIST_COLUMNS}
        rows={filtered}
        renderRow={(r) => (
          <>
            <td>{r.id}</td>
            <td>{r.name}</td>
            <td>{r.nation}</td>
            <td>
              <Pill tone="blue">{r.visa}</Pill>
            </td>
            <td>{r.expDate}</td>
          </>
        )}
      />
    </>
  );
}

const EXPIRE_COLUMNS: Column[] = [
  { header: "학번" },
  { header: "이름" },
  { header: "비자유형" },
  { header: "만료일" },
  { header: "D-day" },
];

export function VisaExpireTable() {
  const [rows, setRows] = React.useState<VisaExpireRow[]>([]);
  React.useEffect(() => {
    getVisaExpireList().then(setRows);
  }, []);

  return (
    <DataTable
      columns={EXPIRE_COLUMNS}
      rows={rows}
      renderRow={(r) => (
        <>
          <td>{r.id}</td>
          <td>{r.name}</td>
          <td>{r.visa}</td>
          <td>{r.expDate}</td>
          <td>
            <Pill tone={r.tone}>{r.dday < 0 ? `${-r.dday}일 경과` : `D-${r.dday}`}</Pill>
          </td>
        </>
      )}
    />
  );
}
