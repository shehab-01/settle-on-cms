/** "대상 아님" entries (WO-U5): typed for a student or row that went away when an upload was undone. Kept and shown
 *  folded; they are not calculated, and are used again when the student or row is uploaded again. */
export function HiddenEntries({
  what,
  columns,
  rows,
  className,
}: {
  what: string;
  columns: string[];
  rows: string[][];
  className?: string;
}) {
  return (
    <details className={`rounded-lg border border-slate-200 bg-white px-4 py-3 text-[12px] ${className ?? ""}`}>
      <summary className="cursor-pointer font-bold text-slate-600">
        대상 아님 {rows.length}건 <span className="font-medium text-slate-400">· 계산에 쓰지 않는 {what}</span>
      </summary>
      <div className="mt-2 text-[11px] font-medium leading-[1.6] text-slate-500">
        업로드를 취소하면서 명단이나 양식에 없게 된 입력입니다. 지우지 않고 보관하며, 같은 학생이나 행을 다시 올리면 다시 쓰입니다.
      </div>
      <table className="mt-2 w-full text-left">
        <thead>
          <tr className="text-[11px] text-slate-400">
            {columns.map((c) => (
              <th key={c} className="py-1 pr-3 font-semibold">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-slate-100">
              {r.map((v, j) => (
                <td key={j} className="py-1 pr-3 tabular-nums text-slate-600">
                  {v}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
