"use client";

import * as React from "react";

/** What stands in for a part of a page that failed (WO-H1); the wording is the work order's. */
export function SectionError({ title, note, onRetry }: { title?: React.ReactNode; note?: string; onRetry: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-slate-200 bg-white p-4">
      {title && <div className="mb-2 text-[13.5px] font-bold text-slate-800">{title}</div>}
      <div className="rounded-md border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-center">
        <div className="text-[13px] font-bold text-slate-700">이 부분을 불러오지 못했습니다.</div>
        <div className="mt-1 text-[11.5px] font-medium text-slate-500">
          {note ? `${note} ` : ""}문제가 계속되면 운영센터에 알려 주세요.
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-[12px] font-bold text-slate-700 hover:border-blue-md hover:text-blue"
        >
          다시 시도
        </button>
      </div>
    </div>
  );
}

type SectionProps = {
  title?: React.ReactNode;
  /** what can still be used while this part is out */
  note?: string;
  /** the data the section draws: when it changes, a failed section is drawn again */
  data?: unknown;
  onRetry?: () => void;
  /** a function, so that working out the section's props is inside the section too */
  children: () => React.ReactNode;
};

/** One part of a page that can fail on its own: an error in it leaves the rest of the page as it is (WO-H1). */
export class Section extends React.Component<SectionProps, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate(before: SectionProps) {
    if (this.state.failed && before.data !== this.props.data) this.setState({ failed: false });
  }

  render() {
    if (this.state.failed) {
      return (
        <SectionError
          title={this.props.title}
          note={this.props.note}
          onRetry={() => {
            this.setState({ failed: false });
            this.props.onRetry?.();
          }}
        />
      );
    }
    return <Draw draw={this.props.children} />;
  }
}

function Draw({ draw }: { draw: () => React.ReactNode }) {
  return <>{draw()}</>;
}
