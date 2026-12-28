"use client";

import * as React from "react";
import { useSearchParams } from "next/navigation";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Notice } from "@/components/common/notice";
import { SectionCard } from "@/components/common/section-card";
import { TenantLink as Link } from "@/components/common/tenant-link";
import { FormField } from "@/components/common/form-field";
import { HelpPopup } from "@/components/common/help-popup";
import { DisclosureUpload } from "@/components/upload/disclosure-upload";
import { FormHelp, type FormInfo } from "@/components/upload/form-help";
import { CONNECT_HELP, MappingEditor } from "@/components/upload/mapping-editor";
import { DISCLOSURE_PARAM, DISCLOSURE_TYPE, UPLOAD_TYPES } from "@/data/upload";
import {
  commitUpload,
  downloadErrorRows,
  saveColumnMapping,
  validateUpload,
  isOfficialSlug,
  slugForIndex,
  UPLOAD_SLUGS,
  INDICATOR_KR,
  type AggregateBlock,
  type AmountBasis,
  type ValidateResult,
  type ValidatedRow,
  type RowResult,
  type CommitResult,
  type ColumnMapping,
  type ReplaceNotice,
  type TermsBlock,
  type UploadRequest,
  type UploadSlug,
} from "@/lib/api/upload";
import { cn } from "@/lib/utils";
import { draftMarked, useClosedYear, useOtherYear } from "@/stores/year-store";

const ACCEPT = ".xlsx,.xls,.csv";
const MAX_ERRORS_SHOWN = 10;

/**
 * 파일 업로드 (wireframe v2 화면 11): choose the form, pick a file, 검증 (row results, 집계 대조, mapping),
 * then 확정. Official forms replace the form's data on confirm; the visa upload keeps the old merge.
 */
export function UploadPanel({ forms, onCommitted }: { forms: FormInfo[]; onCommitted?: () => void }) {
  const params = useSearchParams();
  const [type, setType] = React.useState(params.get("type") === DISCLOSURE_PARAM ? DISCLOSURE_TYPE : UPLOAD_TYPES[0]);
  const chosenForm = forms.find((f) => type.startsWith(`(${f.code})`));
  const typeSelect = (disabled: boolean) => (
    <FormField label="업로드 유형" className="mb-3">
      <div className="flex items-center gap-2">
        <Select value={type} onValueChange={changeType} disabled={disabled}>
          <SelectTrigger className="w-full min-w-0 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[...UPLOAD_TYPES, DISCLOSURE_TYPE].map((t) => (
              <SelectItem key={t} value={t} className="text-xs">
                {t}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {chosenForm && <FormHelp form={chosenForm} forms={forms} />}
      </div>
    </FormField>
  );
  const [file, setFile] = React.useState<File | null>(null);
  const [dragging, setDragging] = React.useState(false);

  const [busy, setBusy] = React.useState<"validate" | "commit" | "errors" | "mapping" | null>(null);
  const [preview, setPreview] = React.useState<ValidateResult | null>(null);
  // the 검증 result whose warnings were checked (WO-U1/U2): a new 검증 needs a new check
  const [ackedFor, setAckedFor] = React.useState<ValidateResult | null>(null);
  const [committed, setCommitted] = React.useState<CommitResult | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const [mappingOpen, setMappingOpen] = React.useState(false);
  const [filter, setFilter] = React.useState<Filter>("all"); // the rows shown under the summary cards
  const rowsRef = React.useRef<HTMLDivElement>(null);

  // official forms: U-18 (tuition) and 집계 대조 (tuition, 법령교육 이수)
  const [amountBasis, setAmountBasis] = React.useState<AmountBasis>("billed");
  const [amountConfirmed, setAmountConfirmed] = React.useState<string | null>(null); // WO-V8: the confirmed header
  const [terms, setTerms] = React.useState<Terms | null>(null); // WO-M2: the semesters of a file that names none
  const [aggregate, setAggregate] = React.useState<Record<string, string>>({});
  const [aggregateReason, setAggregateReason] = React.useState("");

  const inputRef = React.useRef<HTMLInputElement>(null);
  const slug = slugForIndex(UPLOAD_TYPES.indexOf(type)) ?? "student-info";
  const official = isOfficialSlug(slug);
  // a closed year takes no file; the 비자 file is not kept by year, so the current year still takes it
  const closed = useClosedYear();
  const past = useOtherYear();
  const locked = closed !== null && (past !== null || slug !== "visa" || type === DISCLOSURE_TYPE);

  function reset() {
    setPreview(null);
    setCommitted(null);
    setError(null);
    setMappingOpen(false);
    setFilter("all");
    setAmountConfirmed(null);
    setTerms(null);
    setAggregate({});
    setAggregateReason("");
  }

  function pickFile(f: File | null) {
    setFile(f);
    reset();
  }

  const openForm = (next: UploadSlug) => changeType(UPLOAD_TYPES[UPLOAD_SLUGS.indexOf(next)]);

  /** "양식 바꾸기" (WO-H10): the one case where the file is kept, and checked again as the form it looks like. */
  function switchForm(next: UploadSlug) {
    setType(UPLOAD_TYPES[UPLOAD_SLUGS.indexOf(next)]);
    reset();
    return runValidate({ form: next, confirmed: null, chosen: null });
  }

  /** A file chosen for one form never carries over to another: picking a new 업로드 유형 starts empty. */
  function changeType(next: string) {
    setType(next);
    pickFile(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  function request(form: UploadSlug = slug, confirmed = amountConfirmed, chosen = terms): UploadRequest {
    const entered = Object.fromEntries(
      Object.entries(aggregate)
        .filter(([, v]) => v.trim() !== "")
        .map(([k, v]) => [k, Number(v.replaceAll(",", ""))]),
    );
    return {
      options:
        form === "tuition"
          ? {
              amount_basis: amountBasis,
              amount_confirmed: confirmed ?? undefined,
              term_from: chosen?.from,
              term_to: chosen?.to,
            }
          : undefined,
      aggregate: form === slug ? entered : {},
      aggregateReason,
    };
  }

  async function runValidate({
    form = slug,
    confirmed = amountConfirmed,
    chosen = terms,
  }: { form?: UploadSlug; confirmed?: string | null; chosen?: Terms | null } = {}) {
    if (!file) return;
    setBusy("validate");
    setError(null);
    setCommitted(null);
    try {
      const result = await validateUpload(form, file, request(form, confirmed, chosen));
      setPreview(result);
      setFilter("all");
      // a required item without a column: ask for it, unless the file looks like another form's
      const missingColumn = result.errors.some((e) => e.row === 0);
      if (missingColumn && !result.other_form) setMappingOpen(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "검증 중 오류가 발생했습니다.");
    } finally {
      setBusy(null);
    }
  }

  /** "저장하고 적용" (WO-H8): saved for every file with these headers, then this file is checked with it. */
  async function applyMapping(mapping: ColumnMapping) {
    if (!preview) return;
    setBusy("mapping");
    setError(null);
    try {
      await saveColumnMapping(slug, preview.mapping.fingerprint, mapping);
    } catch (e) {
      setMappingOpen(false);
      setError(e instanceof Error ? e.message : "열 연결을 저장하지 못했습니다.");
      setBusy(null);
      return;
    }
    setMappingOpen(false);
    await runValidate();
  }

  function showErrorRows() {
    setFilter("오류");
    setTimeout(() => rowsRef.current?.scrollIntoView({ block: "center", behavior: "smooth" }), 0);
  }

  async function onDownloadErrors() {
    if (!file) return;
    setBusy("errors");
    try {
      const base = file.name.replace(/\.[^.]+$/, "");
      await downloadErrorRows(slug, file, request(), draftMarked(`오류행_${base}.xlsx`));
    } catch (e) {
      setError(e instanceof Error ? e.message : "오류 행을 내려받지 못했습니다.");
    } finally {
      setBusy(null);
    }
  }

  async function onCommit() {
    if (!file) return;
    setBusy("commit");
    setError(null);
    try {
      const result = await commitUpload(slug, file, {
        ...request(),
        acknowledged: needsAck && ackedFor === preview,
      });
      setCommitted(result);
      setPreview(null);
      setMappingOpen(false);
      onCommitted?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "업로드 중 오류가 발생했습니다.");
    } finally {
      setBusy(null);
    }
  }

  // official forms are confirmed only after a clean 검증 (the server checks again on commit), and a warned
  // replacement only once its checkbox is ticked (WO-U1/U2; the server refuses it otherwise)
  const replace = official ? preview?.replace ?? null : null;
  const needsAck = !!replace?.needs_ack;
  const errorRows = preview?.rows ? preview.error : 0;
  const confirmBlocked =
    official && (!preview || preview.can_confirm === false || (needsAck && ackedFor !== preview));

  if (locked) {
    return (
      <SectionCard title="파일 업로드">
        {typeSelect(false)}
        <Notice tone="warn">
          {closed} 평가연도는 마감되어 파일을 올릴 수 없습니다. 고치려면 관리자가{" "}
          <Link href="/dashboard/settings" className="font-bold underline">
            대학 기준 설정
          </Link>
          의 평가연도 관리에서 마감을 해제해야 합니다.
          {past === null && " 비자 파일은 연도와 관계없이 올릴 수 있습니다."}
        </Notice>
      </SectionCard>
    );
  }

  if (type === DISCLOSURE_TYPE) {
    return (
      <SectionCard title="파일 업로드">
        {typeSelect(false)}
        <DisclosureUpload onCommitted={onCommitted} />
      </SectionCard>
    );
  }

  return (
    <SectionCard title="파일 업로드">
      {typeSelect(busy !== null)}

      {slug === "tuition" && (
        <FormField label="등록금 열의 금액은 무엇입니까? 파일은 하나만 올립니다." className="mb-3">
          <div className="flex flex-col gap-2 sm:flex-row">
            {(
              [
                [
                  "billed",
                  "감면 전 고지액 (권장)",
                  "장학금 등으로 줄어들기 전에 학교가 고지한 금액입니다. 입학금과 전형료는 뺍니다. 납부액 파일은 따로 올리지 않습니다.",
                ],
                [
                  "paid",
                  "감면 후 납부액",
                  "학생이 실제로 낸 금액입니다. 이 금액만으로는 고지액을 구할 수 없어 등록금 부담률이 \"확정 불가\"로 표시됩니다.",
                ],
              ] as const
            ).map(([value, label, hint]) => (
              <label
                key={value}
                className={cn(
                  "flex flex-1 cursor-pointer flex-col rounded-md border px-3 py-2 text-[11.5px] font-bold transition",
                  amountBasis === value
                    ? "border-blue bg-blue-lt text-blue"
                    : "border-slate-200 bg-white text-slate-600 hover:border-blue-md",
                )}
              >
                <span className="flex items-center gap-1.5">
                  <input
                    type="radio"
                    name="amount-basis"
                    className="h-3 w-3"
                    checked={amountBasis === value}
                    onChange={() => {
                      setAmountBasis(value);
                      setPreview(null);
                    }}
                  />
                  {label}
                </span>
                <span className="mt-0.5 pl-[18px] text-[10.5px] font-medium leading-[1.55] text-slate-500">{hint}</span>
              </label>
            ))}
          </div>
          {amountBasis === "paid" && (
            <div className="mt-2 rounded-md border border-amber/60 bg-amber-lt px-3 py-2 text-[11.5px] font-semibold leading-[1.6] text-amber-ink">
              고지액을 구할 수 없어 판정이 확정되지 않습니다. 가능하면 감면 전 고지액이 들어 있는 파일을 올려 주세요.
            </div>
          )}
          <div className="mt-2 text-[10.5px] font-medium leading-[1.65] text-slate-500">
            <b>양식 6 안내.</b> 등록금 총액은 고지금액(장학금 지급 등으로 감면되기 전 고지금액, 단 입학금·전형료 제외)입니다.
            납부일자는 분할납부한 경우 기준일 내에 완납자만 포함하고, 최종 납부일자만 적습니다.
          </div>
        </FormField>
      )}

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(e) => {
          pickFile(e.target.files?.[0] ?? null);
          e.target.value = ""; // the same file can be picked again (e.g. after switching the form)
        }}
      />

      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pickFile(e.dataTransfer.files?.[0] ?? null);
        }}
        className={cn(
          "cursor-pointer rounded-xl border-[1.5px] border-dashed px-4 py-[30px] text-center text-xs font-semibold transition",
          dragging
            ? "border-blue bg-blue-lt text-blue"
            : "border-slate-300 bg-slate-50 text-slate-400 hover:border-blue hover:bg-blue-lt hover:text-blue",
        )}
      >
        {file ? (
          <>
            <span className="text-blue">{file.name}</span>
            <div className="mt-1.5 text-[10.5px] font-medium text-slate-400">
              {(file.size / 1024).toFixed(1)} KB · 다른 파일을 선택하려면 클릭
            </div>
          </>
        ) : (
          <>
            엑셀 파일을 드래그하거나 클릭하여 업로드
            <div className="mt-1.5 text-[10.5px] font-medium text-slate-400">
              지원 형식 .xlsx, .xls, .csv (최대 {official ? "50,000" : "20,000"}행)
            </div>
          </>
        )}
      </div>

      <div className="mt-3 rounded-md border border-blue-md bg-blue-lt px-[13px] py-[10px] text-[11.5px] font-medium leading-[1.6] text-blue">
        {official ? (
          <>
            <b>이 양식은 이전 데이터를 대체합니다.</b> 확정하면 이 양식의 기존 자료가 지워지고 파일 내용으로
            바뀝니다{slug === "student-info" ? " (파일에 없는 학생은 삭제)" : ""}. 공식 양식을 쓰면 열이 자동으로
            연결되고, 다른 형식의 파일은 &ldquo;열 연결 확인·수정&rdquo;에서 열을 고르면 같은 머리글의 파일에 자동 적용됩니다.
            {chosenForm?.columns?.some((c) => c.note) && (
              <>
                {" "}
                <b>{chosenForm.columns.map((c) => c.note).filter(Boolean).join(" · ")}</b>입니다.
              </>
            )}
          </>
        ) : (
          <>
            <b>이 양식은 기존 자료에 합쳐집니다</b> (학번 기준으로 갱신·추가, 이전 데이터는 지우지 않음). 업로드
            전 반드시 템플릿 양식을 사용하세요.
          </>
        )}
      </div>

      {error && (
        <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-[13px] py-[10px] text-[11.5px] font-semibold text-red-600">
          {error}
        </div>
      )}

      {preview && (
        <SummaryBar
          result={preview}
          official={official}
          filter={filter}
          busy={busy !== null}
          onFilter={setFilter}
          onConnect={() => setMappingOpen(true)}
        />
      )}

      {preview?.other_form && (
        <Ask
          text={`이 파일은 "${preview.other_form.name}" 양식 같습니다.`}
          detail={`머리글 ${preview.other_form.columns}개 중 ${preview.other_form.matched}개가 일치합니다. 지금 고른 "${preview.other_form.chosen}" 양식과는 ${preview.other_form.chosen_matched}개만 일치합니다.`}
          button="양식 바꾸기"
          busy={busy !== null}
          onClick={() => switchForm(preview.other_form!.slug)}
        />
      )}
      {!preview?.other_form &&
        (preview?.first ?? []).map((f) => (
          <Ask
            key={f.form}
            text={f.message}
            detail={f.detail}
            button={`(${f.form}) 업로드로 가기`}
            busy={busy !== null}
            onClick={() => openForm(f.slug)}
          />
        ))}

      {preview && (
        <div ref={rowsRef}>
          {official && preview.rows ? (
            <RowCheckCard result={preview} filter={filter} />
          ) : (
            <PreviewCard result={preview} />
          )}
        </div>
      )}

      {preview?.aggregate && (
        <AggregateCard
          block={preview.aggregate}
          values={aggregate}
          reason={aggregateReason}
          busy={busy !== null}
          onChange={(key, v) => setAggregate((a) => ({ ...a, [key]: v }))}
          onReasonChange={setAggregateReason}
          onRecheck={() => runValidate()}
        />
      )}

      {preview?.terms && (
        <TermsCard
          block={preview.terms}
          busy={busy !== null}
          onChange={(next) => {
            setTerms(next);
            runValidate({ chosen: next });
          }}
        />
      )}

      {preview?.amount_check && (
        <AmountCheckCard
          header={preview.amount_check.header}
          confirmed={preview.amount_check.confirmed}
          busy={busy !== null}
          onConfirm={(on) => {
            const header = on ? preview.amount_check!.header : null;
            setAmountConfirmed(header);
            runValidate({ confirmed: header });
          }}
        />
      )}

      {preview && official && (preview.blockers?.length ?? 0) > 0 && (
        <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-[13px] py-[10px] text-[11px] font-semibold leading-[1.7] text-red-600">
          {preview.blockers!.map((b) => (
            <div key={b}>{b}</div>
          ))}
          {errorRows > 0 && (
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <button
                onClick={showErrorRows}
                className="shrink-0 rounded-md border border-red-300 bg-white px-[10px] py-[4px] text-[10.5px] font-bold text-red-600 transition hover:bg-red-100"
              >
                오류 행 보기
              </button>
              <button
                onClick={onDownloadErrors}
                disabled={busy !== null}
                className="shrink-0 rounded-md border border-red-300 bg-white px-[10px] py-[4px] text-[10.5px] font-bold text-red-600 transition hover:bg-red-100 disabled:opacity-50"
              >
                {busy === "errors" ? "내려받는 중…" : "오류 행 내려받기"}
              </button>
              <span className="min-w-[200px] flex-1 text-[11px] font-bold leading-[1.5]">
                {slug === "student-info"
                  ? "고친 행만 올리면 나머지 학생이 삭제됩니다. 전체 파일을 고쳐서 올려 주세요."
                  : "고친 행만 올리면 나머지 행이 지워집니다. 전체 파일을 고쳐서 올려 주세요."}
              </span>
            </div>
          )}
        </div>
      )}

      {preview && mappingOpen && (
        <MappingEditor
          key={preview.mapping?.fingerprint}
          form={chosenForm ? `양식 (${chosenForm.code}) ${chosenForm.title}` : ""}
          block={preview.mapping}
          busy={busy !== null}
          onApply={applyMapping}
          onClose={() => setMappingOpen(false)}
        />
      )}

      {replace && preview?.can_confirm !== false && (
        <ReplaceCard
          notice={replace}
          checked={ackedFor === preview}
          onCheck={(on) => setAckedFor(on ? preview : null)}
        />
      )}

      {committed && <CommitCard result={committed} />}

      <div className="mt-[14px] flex items-center justify-end gap-2">
        {official && file && !preview && !committed && (
          <span className="mr-auto text-[10.5px] font-semibold text-slate-400">파일 검증 후 확정할 수 있습니다</span>
        )}
        {preview && confirmBlocked && (
          <span className="mr-auto min-w-0 text-[11px] font-bold leading-[1.5] text-red">
            {preview.can_confirm === false ? (preview.blockers?.[0] ?? "확정할 수 없습니다") : "위 확인란에 체크하면 확정할 수 있습니다"}
            {errorRows > 0 && (
              <>
                {" · "}
                <button type="button" onClick={showErrorRows} className="underline underline-offset-2 hover:opacity-80">
                  오류 행 보기
                </button>
              </>
            )}
          </span>
        )}
        <button
          onClick={() => runValidate()}
          disabled={!file || busy !== null}
          className="shrink-0 rounded-lg bg-slate-100 px-[14px] py-[6px] text-[11.5px] font-bold text-slate-700 transition hover:bg-slate-200 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "validate" ? "검증 중…" : "파일 검증"}
        </button>
        <button
          onClick={onCommit}
          disabled={!file || busy !== null || confirmBlocked}
          className="shrink-0 rounded-lg bg-blue px-[14px] py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy === "commit" ? "업로드 중…" : "업로드 확정"}
        </button>
      </div>
    </SectionCard>
  );
}

function Stat({
  label,
  value,
  tone,
  active,
  onClick,
}: {
  label: string;
  value: number;
  tone?: "green" | "red" | "amber" | "orange" | "slate";
  active?: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!onClick}
      className={cn(
        "flex flex-col items-center rounded-md border px-2 py-[7px] transition",
        active ? "border-blue bg-blue-lt" : "border-transparent bg-slate-50",
        onClick && "hover:border-blue-md",
      )}
    >
      <span
        className={cn(
          "text-[15px] font-extrabold tabular-nums",
          tone === "green" && "text-green",
          tone === "red" && "text-red",
          tone === "amber" && "text-amber-ink",
          tone === "orange" && "text-orange",
          (!tone || tone === "slate") && "text-slate-700",
        )}
      >
        {value}
      </span>
      <span className="mt-0.5 text-[10px] font-bold text-slate-400">{label}</span>
    </button>
  );
}

/** One thing to do before going on, with its button (WO-H10, H13). */
function Ask({
  text,
  detail,
  button,
  busy,
  onClick,
}: {
  text: string;
  detail: string;
  button: string;
  busy: boolean;
  onClick: () => void;
}) {
  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-orange/40 bg-orange-lt px-[13px] py-[10px] text-[12px] leading-[1.6] text-orange">
      <div className="min-w-[200px] flex-1">
        <div className="font-bold">{text}</div>
        <div className="text-[11px] font-medium text-slate-600">{detail}</div>
      </div>
      <button
        type="button"
        onClick={onClick}
        disabled={busy}
        className="shrink-0 rounded-lg bg-orange px-3 py-[6px] text-[11.5px] font-bold text-white transition hover:opacity-90 disabled:opacity-50"
      >
        {button}
      </button>
    </div>
  );
}

/** The counts of the 검증 (each filters the rows) and "열 연결 확인·수정"; stays at the top while the rows scroll
 * (WO-H8, H12). */
function SummaryBar({
  result,
  official,
  filter,
  busy,
  onFilter,
  onConnect,
}: {
  result: ValidateResult;
  official: boolean;
  filter: Filter;
  busy: boolean;
  onFilter: (f: Filter) => void;
  onConnect: () => void;
}) {
  const checks = result.mapping.checks;
  const required = result.mapping.fields.filter((f) => f.required && f.state && f.state !== "ok" && f.state !== "none").length;
  const toggle = (f: Filter) => onFilter(filter === f ? "all" : f);
  const stats: [Exclude<Filter, "all" | "정상" | "소명자">, number, "red" | "amber" | "orange" | "slate"][] = [
    ["오류", result.error, "red"],
    ["경고", result.warning ?? 0, "amber"],
    ["미입력", result.missing ?? 0, "orange"],
    ["집계 제외", result.excluded ?? 0, "slate"],
  ];
  return (
    <div className="sticky -top-1 z-20 mt-3 rounded-lg border border-slate-200 bg-white p-2.5 shadow-[0_4px_10px_rgba(16,24,40,.08)]">
      {official && result.rows ? (
        <div className="grid grid-cols-5 gap-2">
          <Stat label="전체" value={result.total} active={filter === "all"} onClick={() => onFilter("all")} />
          {stats.map(([label, value, tone]) => (
            <Stat
              key={label}
              label={label}
              value={value}
              tone={value ? tone : "slate"}
              active={filter === label}
              onClick={() => toggle(label)}
            />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-2">
          <Stat label="총 행수" value={result.total} />
          <Stat label="성공" value={result.valid} tone="green" />
          <Stat label="오류" value={result.error} tone={result.error ? "red" : undefined} />
        </div>
      )}
      <div className="mt-2 flex items-center gap-2">
        <button
          type="button"
          onClick={onConnect}
          disabled={busy}
          className={cn(
            "flex flex-1 items-center justify-center gap-2 rounded-lg border px-3 py-[9px] text-[13px] font-bold transition disabled:opacity-50",
            checks > 0
              ? "border-orange bg-orange text-white hover:opacity-90"
              : "border-blue-md bg-blue-lt text-blue hover:border-blue",
          )}
        >
          열 연결 확인·수정
          {checks > 0 && (
            <span className="rounded bg-white px-1.5 py-[1px] text-[11.5px] text-orange">
              확인 필요 {checks} (필수 {required} · 선택 {checks - required})
            </span>
          )}
        </button>
        <HelpPopup title="열 연결 확인·수정" summary={CONNECT_HELP} />
      </div>
      {result.mapping.profile_applied && (
        <div className="mt-1.5 text-[10.5px] font-semibold text-blue">저장된 열 연결이 자동 적용되었습니다</div>
      )}
    </div>
  );
}

/** The visa upload (old merge path): what it changes and the first errors. */
function PreviewCard({ result }: { result: ValidateResult }) {
  const label = (field: string) => result.mapping.fields.find((f) => f.field === field)?.label ?? field;
  const shown = result.errors.slice(0, MAX_ERRORS_SHOWN);
  const more = result.error - shown.length;
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="mb-1 text-[11px] font-bold text-slate-500">검증 결과</div>
      <div className="text-[10.5px] font-semibold text-slate-400">
        신규 {result.preview.insert}건 · 수정 {result.preview.update}건
      </div>
      {shown.length > 0 && (
        <div className="mt-2 flex flex-col gap-1">
          {shown.map((e, i) => (
            <div
              key={i}
              className="rounded border border-red-200 bg-red-50 px-2 py-1 text-[10.5px] font-medium text-red-600"
            >
              {e.row > 0 && `행 ${e.row} · `}
              {label(e.field)} · {e.message}
            </div>
          ))}
          {more > 0 && (
            <div className="text-[10.5px] font-semibold text-slate-400">
              외 {more}건의 오류가 더 있습니다.
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const RESULT_STYLE: Record<RowResult, string> = {
  정상: "bg-green-lt text-green",
  경고: "bg-amber-lt text-amber-ink",
  오류: "bg-red-lt text-red",
  미입력: "bg-orange-lt text-orange",
  "집계 제외": "bg-slate-100 text-slate-500",
  소명자: "bg-purple-lt text-purple",
};

type Filter = "all" | RowResult;

type Terms = Pick<TermsBlock, "from" | "to">;

/** WO-M2: a From·To file whose header does not say which semesters they are; the two 산출 학기 by default. */
function TermsCard({ block, busy, onChange }: { block: TermsBlock; busy: boolean; onChange: (terms: Terms) => void }) {
  function pick(side: keyof Terms, value: string) {
    const other = side === "from" ? "to" : "from";
    // choosing the other side's semester swaps the two
    onChange({ from: block.from, to: block.to, [side]: value, ...(block[other] === value && { [other]: block[side] }) });
  }
  return (
    <div className="mt-3 rounded-md border border-amber/60 bg-amber-lt px-[13px] py-[10px] text-[11.5px] leading-[1.7] text-amber-ink">
      <div className="font-bold">학기 확인: 파일에 어느 학기인지 적혀 있지 않습니다</div>
      <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1.5">
        {(["from", "to"] as const).map((side) => (
          <label key={side} className="flex items-center gap-2 font-bold">
            {side === "from" ? "From 학기" : "To 학기"}
            <select
              value={block[side]}
              disabled={busy}
              onChange={(e) => pick(side, e.target.value)}
              className="rounded-md border border-amber/60 bg-white px-2 py-[3px] text-[11px] font-semibold text-slate-700 outline-none focus:border-blue"
            >
              {block.choices.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <div className="mt-1 font-medium">다르면 바꿔 주세요. 확정하면 이 학기로 저장됩니다.</div>
    </div>
  );
}

/** WO-V8: a 고지액 column named 납입액/납부액 does not say whether it is before 감면, so the user must. */
function AmountCheckCard({
  header,
  confirmed,
  busy,
  onConfirm,
}: {
  header: string;
  confirmed: boolean;
  busy: boolean;
  onConfirm: (on: boolean) => void;
}) {
  return (
    <div className="mt-3 rounded-md border border-amber/60 bg-amber-lt px-[13px] py-[10px] text-[11.5px] leading-[1.7] text-amber-ink">
      <div className="font-bold">열 이름 확인: {header} → 등록금 총액(고지액)</div>
      <div className="font-semibold">파일의 &ldquo;{header}&rdquo; 열이 감면 전 금액인지 확인이 필요합니다.</div>
      <label className="mt-1.5 flex cursor-pointer items-center gap-2 font-bold">
        <input
          type="checkbox"
          checked={confirmed}
          disabled={busy}
          onChange={(e) => onConfirm(e.target.checked)}
          className="h-[14px] w-[14px] accent-[var(--blue)]"
        />
        이 열은 감면 전 고지액입니다.
      </label>
      {!confirmed && <div className="mt-1 font-medium">감면 후 금액이면 위에서 &lsquo;감면 후 납부액&rsquo;을 고르고 다시 검증하세요.</div>}
    </div>
  );
}

/** What 확정 replaces (WO-U1), with the warnings that need the checkbox (rows drop 30%+, students deleted,
 *  소명 typed on screen replaced, the same content as the upload applied now: WO-U1, U2). */
function ReplaceCard({
  notice,
  checked,
  onCheck,
}: {
  notice: ReplaceNotice;
  checked: boolean;
  onCheck: (on: boolean) => void;
}) {
  const warned = notice.warnings.length > 0;
  return (
    <div
      className={cn(
        "mt-3 rounded-md border px-[13px] py-[10px] text-[11.5px] leading-[1.7]",
        warned ? "border-amber/60 bg-amber-lt text-amber-ink" : "border-slate-200 bg-slate-50 text-slate-700",
      )}
    >
      <div className="font-bold">{notice.summary}</div>
      {notice.existing > 0 && <Comparison notice={notice} />}
      {(notice.notices ?? []).map((n) => (
        <div key={n} className="mt-1 font-semibold">
          {n}
        </div>
      ))}
      {warned && (
        <>
          <ul className="mt-1 list-disc pl-4 font-semibold">
            {notice.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
          <label className="mt-2 flex cursor-pointer items-center gap-2 font-bold">
            <input
              type="checkbox"
              checked={checked}
              onChange={(e) => onCheck(e.target.checked)}
              className="h-[14px] w-[14px] accent-[var(--blue)]"
            />
            위 내용을 확인했고 그대로 반영합니다
          </label>
        </>
      )}
    </div>
  );
}

function change(before: number, after: number): string {
  const d = after - before;
  if (d === 0) return "변화 없음";
  const pct = before > 0 ? ` (${d > 0 ? "+" : ""}${Math.round((d * 100) / before)}%)` : "";
  return `${d > 0 ? "+" : ""}${d}${pct}`;
}

/** Wireframe 14: 현재 적용 중 / 새 파일 / 변화, and the students form (1) would delete. */
function Comparison({ notice }: { notice: ReplaceNotice }) {
  const [listed, setListed] = React.useState(false);
  const deleted = notice.deleted_students ?? [];
  const cell = "border border-slate-200 px-2 py-1 text-left";
  const lines: [string, number, number][] = [
    ...(notice.kind === "students"
      ? []
      : [[notice.kind === "language" ? "건수 (성적·소명)" : "행 수", notice.existing, notice.incoming] as [string, number, number]]),
    ...(notice.students ? [["학생 수", ...notice.students] as [string, number, number]] : []),
  ];
  return (
    <div className="mt-2 overflow-x-auto">
      <table className="w-full border-collapse bg-white text-[11px] font-medium text-slate-700">
        <thead className="bg-slate-50 text-slate-500">
          <tr>
            {["항목", "현재 적용 중", "새 파일", "변화"].map((h) => (
              <th key={h} className={cn(cell, "font-bold")}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className={cell}>파일</td>
            <td className={cn(cell, "break-all")}>
              {notice.current?.file_name || "파일 이름 기록 없음"}
              {notice.current && <div className="text-[10px] text-slate-400">{notice.current.datetime} (한국 시간)</div>}
            </td>
            <td className={cn(cell, "break-all")}>
              {notice.file_name}
              <div className="text-[10px] text-slate-400">지금 올린 파일</div>
            </td>
            <td className={cell} />
          </tr>
          {lines.map(([label, before, after]) => (
            <tr key={label} className="tabular-nums">
              <td className={cell}>{label}</td>
              <td className={cell}>{before}</td>
              <td className={cell}>{after}</td>
              <td className={cn(cell, after < before && "font-bold text-red")}>{change(before, after)}</td>
            </tr>
          ))}
          {(notice.deleted ?? 0) > 0 && (
            <tr>
              <td className={cell}>삭제될 학생</td>
              <td className={cell}>—</td>
              <td className={cell}>
                {notice.deleted}명{" "}
                <button type="button" onClick={() => setListed((v) => !v)} className="font-bold text-blue underline">
                  {listed ? "명단 닫기" : "명단 보기"}
                </button>
              </td>
              <td className={cn(cell, "font-bold text-red")}>확인 필요</td>
            </tr>
          )}
        </tbody>
      </table>
      {listed && (
        <div className="mt-1 max-h-[160px] overflow-y-auto rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700">
          {deleted.map((s) => (
            <div key={s.student_no}>
              {s.student_no} {s.name}
            </div>
          ))}
          {(notice.deleted ?? 0) > deleted.length && <div>외 {(notice.deleted ?? 0) - deleted.length}명</div>}
        </div>
      )}
    </div>
  );
}

/** 행별 검증 (official forms): notices and the row table with each row's result and reasons. */
function RowCheckCard({ result, filter }: { result: ValidateResult; filter: Filter }) {
  const rows = result.rows ?? [];
  const shown = filter === "all" ? rows : rows.filter((r) => r.result === filter);
  const columns = result.columns ?? [];
  const p = result.preview;

  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="mb-2 flex items-baseline justify-between">
        <span className="text-[11px] font-bold text-slate-500">
          행별 검증 · {result.title}
          {filter !== "all" && ` · ${filter} 행만 표시`}
        </span>
        <span className="text-[10.5px] font-semibold text-slate-400">
          {p.update ? `신규 ${p.insert} · 수정 ${p.update}` : `반영 ${p.insert}건`}
          {p.delete ? ` · ${result.form === "1" ? "삭제" : "교체"} ${p.delete}건` : ""}
        </span>
      </div>
      {(result.notices?.length ?? 0) > 0 && (
        <div className="mt-2 flex flex-col gap-1">
          {result.notices!.map((n) => (
            <div
              key={n}
              className="rounded border border-amber/40 bg-amber-lt px-2 py-1 text-[10.5px] font-semibold text-amber-ink"
            >
              {n}
            </div>
          ))}
        </div>
      )}

      {rows.length > 0 && (
        <div className="mt-2 max-h-[340px] overflow-auto rounded-md border border-slate-100">
          <table className="w-full border-collapse text-[10.5px]">
            <thead className="sticky top-0 bg-slate-50 text-slate-500">
              <tr>
                <th className="px-2 py-[5px] text-left font-bold">행</th>
                {columns.map((c) => (
                  <th key={c.key} className="whitespace-nowrap px-2 py-[5px] text-left font-bold">
                    {c.header}
                  </th>
                ))}
                <th className="px-2 py-[5px] text-left font-bold">결과</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <RowLine key={`${r.label}`} row={r} columns={columns.map((c) => c.key)} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows.length < result.total && (
        <div className="mt-1 text-[10px] font-semibold text-slate-400">
          앞쪽 행과 오류 행만 표시합니다. 오류 행은 &lsquo;오류 행 내려받기&rsquo;로 모두 확인하세요.
        </div>
      )}
    </div>
  );
}

function RowLine({ row, columns }: { row: ValidatedRow; columns: string[] }) {
  return (
    <tr className="border-t border-slate-100 align-top">
      <td className="whitespace-nowrap px-2 py-[5px] font-semibold text-slate-500">{row.label}</td>
      {columns.map((k) => (
        <td key={k} className="whitespace-nowrap px-2 py-[5px] font-medium text-slate-700 tabular-nums">
          {row.cells[k] ?? ""}
        </td>
      ))}
      <td className="px-2 py-[5px]">
        <span className={cn("whitespace-nowrap rounded px-1.5 py-[1px] font-bold", RESULT_STYLE[row.result])}>
          {row.result}
        </span>
        {row.messages.length > 0 && (
          <div className="mt-0.5 min-w-[160px] font-medium leading-[1.5] text-slate-500">
            {row.messages.join(" · ")}
          </div>
        )}
      </td>
    </tr>
  );
}

/** 집계 대조 (WO §8): the school's own 집계셀 against the roster recount; differences need a reason. */
function AggregateCard({
  block,
  values,
  reason,
  busy,
  onChange,
  onReasonChange,
  onRecheck,
}: {
  block: AggregateBlock;
  values: Record<string, string>;
  reason: string;
  busy: boolean;
  onChange: (key: string, value: string) => void;
  onReasonChange: (v: string) => void;
  onRecheck: () => void;
}) {
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-white p-3">
      <div className="text-[11px] font-bold text-slate-500">집계 대조</div>
      <div className="mb-2 text-[10.5px] font-medium leading-[1.6] text-slate-400">
        서식 집계값은 명단과 연결되어 있지 않아 다시 합산해 비교합니다. 학교가 제출할 값을 입력하세요.
      </div>
      <table className="w-full border-collapse text-[10.5px]">
        <thead className="text-slate-500">
          <tr>
            <th className="px-2 py-[5px] text-left font-bold">항목</th>
            <th className="px-2 py-[5px] text-right font-bold">입력값</th>
            <th className="px-2 py-[5px] text-right font-bold">명단 합산</th>
            <th className="px-2 py-[5px] text-right font-bold">차이</th>
          </tr>
        </thead>
        <tbody>
          {block.items.map((i) => (
            <tr key={i.key} className="border-t border-slate-100">
              <td className="px-2 py-[4px] font-semibold text-slate-600">{i.label}</td>
              <td className="px-2 py-[4px] text-right">
                <input
                  inputMode="numeric"
                  value={values[i.key] ?? (i.entered === null ? "" : String(i.entered))}
                  onChange={(e) => onChange(i.key, e.target.value)}
                  className="w-[90px] rounded border border-slate-200 px-1.5 py-[2px] text-right tabular-nums outline-none focus:border-blue"
                />
              </td>
              <td className="px-2 py-[4px] text-right font-medium tabular-nums text-slate-700">
                {i.computed.toLocaleString()}
              </td>
              <td
                className={cn(
                  "px-2 py-[4px] text-right font-bold tabular-nums",
                  i.diff ? "text-red" : "text-slate-400",
                )}
              >
                {i.diff === null ? "—" : i.diff.toLocaleString()}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {block.differences > 0 && (
        <div className="mt-2">
          <div className="mb-1 text-[10.5px] font-bold text-red">차이 {block.differences}건: 사유 입력 필요</div>
          <textarea
            value={reason}
            onChange={(e) => onReasonChange(e.target.value)}
            rows={2}
            placeholder="예: 교외장학금을 포함해 집계했습니다"
            className="w-full rounded-md border border-slate-200 px-2 py-1 text-[11px] outline-none focus:border-blue"
          />
        </div>
      )}
      <div className="mt-2 flex justify-end">
        <button
          onClick={onRecheck}
          disabled={busy}
          className="rounded-md bg-slate-100 px-[10px] py-[4px] text-[10.5px] font-bold text-slate-600 transition hover:bg-slate-200 disabled:opacity-50"
        >
          다시 대조
        </button>
      </div>
    </div>
  );
}

function CommitCard({ result }: { result: CommitResult }) {
  const r = result.recalc;
  const replaced = result.replaced;
  return (
    <div className="mt-3 rounded-lg border border-green-200 bg-green-50 p-3">
      <div className="mb-2 text-[11px] font-bold text-green-700">업로드 완료 · {result.type}</div>
      <div className="text-[11px] font-semibold text-slate-600">
        총 {result.total} · 성공 <span className="font-bold text-green">{result.success}</span>
        {!/^0(명|행)$/.test(result.error) && (
          <>
            {" "}· 오류 <span className="font-bold text-red">{result.error}</span>
          </>
        )}
      </div>
      {replaced && (
        <div className="mt-1 text-[10.5px] font-semibold text-slate-500">
          {result.form === "1"
            ? `신규 ${replaced.insert} · 수정 ${replaced.update} · 삭제 ${replaced.delete}`
            : `기존 ${replaced.delete}건을 ${replaced.insert}건으로 교체`}
        </div>
      )}
      {result.ieqas && (
        <div className="mt-2 rounded-md border border-slate-200 bg-white px-[10px] py-2 text-[10.5px] font-semibold text-slate-600">
          <span className="font-bold text-slate-700">IEQAS 재계산</span>{" "}
          {result.ieqas.ok ? result.ieqas.label : <span className="text-red">실패 · {result.ieqas.error}</span>}
        </div>
      )}
      {r && <RecalcLine recalc={r} />}
    </div>
  );
}

function RecalcLine({ recalc }: { recalc: NonNullable<CommitResult["recalc"]> }) {
  const name = INDICATOR_KR[recalc.indicator] ?? recalc.indicator;
  if (recalc.sub_results) {
    return (
      <div className="mt-2 rounded-md border border-slate-200 bg-white px-[10px] py-2 text-[10.5px] font-semibold text-slate-600">
        <span className="font-bold text-slate-700">{name} 재계산</span>
        {recalc.sub_results.map((s) => (
          <span key={s.applicant_type} className="ml-2">
            {s.applicant_type} {s.calculated_value}%{" "}
            <span className={s.passed ? "text-green" : "text-red"}>
              {s.passed ? "충족" : "미달"}
            </span>
          </span>
        ))}
      </div>
    );
  }
  return (
    <div className="mt-2 rounded-md border border-slate-200 bg-white px-[10px] py-2 text-[10.5px] font-semibold text-slate-600">
      <span className="font-bold text-slate-700">{name} 재계산</span>{" "}
      {recalc.calculated_value}%{" "}
      <span className={recalc.passed ? "text-green" : "text-red"}>
        {recalc.passed ? "충족" : "미달"}
      </span>
      {recalc.risk_status && recalc.risk_status !== "NORMAL" && (
        <span className="ml-1 text-red">· {recalc.risk_status}</span>
      )}
    </div>
  );
}
