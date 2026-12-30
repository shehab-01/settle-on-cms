import texts from "@/data/official-text.json";

import type { HelpKey } from "./help-tip";

/**
 * The part of the form beside its table, "산식, 작성방법 및 유의사항", closed until asked for (WO-34, 4).
 * `columns` are the headings of the table with the form's explanation of each.
 */
export function FormGuide({ guide, columns }: { guide: HelpKey[]; columns: { label: string; k: HelpKey }[] }) {
  if (!guide.length && !columns.length) return null;
  const source = texts[(guide[0] ?? columns[0].k) as HelpKey].source.replace(/ (산식|참고사항|작성방법 및 유의사항|유의사항|작성요령)$/, "");
  return (
    <details className="mt-3 rounded-md border border-slate-200 bg-slate-50/60 px-3 py-2 text-[11.5px] leading-[1.7] text-slate-600">
      <summary className="cursor-pointer font-bold text-slate-600 hover:text-blue">산식, 작성방법 및 유의사항 (서식 원문)</summary>
      {guide.map((k) => (
        <div key={k} className="mt-2">
          {texts[k].title && <div className="font-bold text-slate-700">{texts[k].title}</div>}
          {texts[k].lines.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
        </div>
      ))}
      {columns.length > 0 && (
        <div className="mt-2">
          <div className="font-bold text-slate-700">세부현황 작성요령</div>
          <dl className="mt-1 grid gap-x-4 gap-y-1 sm:grid-cols-[minmax(130px,max-content)_1fr]">
            {columns.map(({ label, k }) => (
              <div key={label} className="contents">
                <dt className="font-semibold text-slate-700">{label}</dt>
                <dd className="mb-1 sm:mb-0">
                  {texts[k].lines.map((line, i) => (
                    <p key={i}>{line}</p>
                  ))}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <div className="mt-2 border-t border-slate-200 pt-1.5 text-[10px] font-semibold text-slate-400">{source}</div>
    </details>
  );
}
