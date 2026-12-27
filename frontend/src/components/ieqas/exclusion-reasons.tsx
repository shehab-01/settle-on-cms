import * as React from "react";

import { HelpPopup } from "@/components/common/help-popup";
import texts from "@/data/exclusion-help.json";

type Entry = { starts: string; meaning: string; basis: string; fix?: string };
const ENTRIES = texts.reasons as Entry[];

/** 사유 of a row that is out of the calculation, each with an ⓘ for its meaning and basis (WO-H6), then the warnings.
 * The texts are in data/exclusion-help.json. */
export function ExclusionReasons({ reasons, warnings, excluded }: { reasons: string[]; warnings: string[]; excluded: boolean }) {
  return [...reasons, ...warnings].map((text, i) => {
    const entry = excluded && i < reasons.length ? ENTRIES.find((e) => text.startsWith(e.starts)) : undefined;
    return (
      <React.Fragment key={`${i}-${text}`}>
        {i > 0 && " · "}
        {text}
        {entry && (
          <HelpPopup
            icon="i"
            className="ml-1 align-middle"
            title={`집계 제외 · ${entry.starts}`}
            summary={entry.meaning || text}
            rows={[
              ...(entry.basis ? [["근거", entry.basis] as [string, string]] : []),
              ["바꾸려면", entry.fix ?? texts.fix],
            ]}
          />
        )}
      </React.Fragment>
    );
  });
}
