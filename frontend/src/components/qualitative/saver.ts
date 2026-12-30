import { chosenYear } from "@/lib/eval-year";
import { getQualText, putQualDone, putQualText, type QualDraft, type QualText } from "@/lib/api/qualitative";

const WAIT_MS = 1500;

export type SaveStatus = {
  /** saved: nothing is waiting */
  phase: "saved" | "waiting" | "saving" | "failed";
  error?: string;
  /** Saving goes on only after the page is loaded again: somebody else saved the text, or the year was closed. */
  stopped?: boolean;
};

/** The save on its way; a text is loaded only after it, so going back to a 지표 never shows an older one. */
let inFlight: Promise<unknown> = Promise.resolve();

export async function loadText(code: string) {
  await inFlight;
  return getQualText(code);
}

/** Saves one text while it is typed: a moment after the last change, one request at a time, each naming the version it
 * started from. */
export class Saver {
  private saved: string;
  private savedRule: string;
  private draft: QualDraft;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private running: Promise<boolean> | null = null;
  private readonly year = chosenYear();
  private status: SaveStatus = { phase: "saved" };

  constructor(
    private readonly code: string,
    private version: number,
    draft: QualDraft,
    private readonly tell: { status: (s: SaveStatus) => void; saved: (t: QualText) => void },
  ) {
    this.draft = draft;
    this.saved = JSON.stringify(draft);
    this.savedRule = JSON.stringify(draft.rule);
  }

  get dirty(): boolean {
    return JSON.stringify(this.draft) !== this.saved;
  }

  get currentVersion(): number {
    return this.version;
  }

  /** What is on the screen now; ``false`` when it is what is stored already. */
  change(draft: QualDraft): boolean {
    this.draft = draft;
    clearTimeout(this.timer);
    if (this.status.stopped) return true;
    if (!this.dirty) {
      if (!this.running) this.set({ phase: "saved" });
      return false;
    }
    if (!this.running) this.set({ phase: "waiting" });
    this.timer = setTimeout(() => void this.flush(), WAIT_MS);
    return true;
  }

  /** Save now what is not saved yet; ``true`` when nothing is left. */
  flush(): Promise<boolean> {
    clearTimeout(this.timer);
    if (this.running) return this.running;
    if (this.status.stopped) return Promise.resolve(!this.dirty);
    if (!this.dirty) return Promise.resolve(true);
    this.running = this.run().finally(() => {
      this.running = null;
    });
    inFlight = this.running;
    return this.running;
  }

  /** 완료로 표시 or 완료 취소, after what is on the screen is saved. */
  async mark(done: boolean): Promise<boolean> {
    if (!(await this.flush())) return false;
    return this.send(() => putQualDone(this.code, this.version, done));
  }

  private async run(): Promise<boolean> {
    while (this.dirty) {
      const draft = this.draft;
      // 종합 판정 can change the 30% 규정 too: one that was not changed here is not sent
      const rule = JSON.stringify(draft.rule);
      const sent = rule === this.savedRule ? { ...draft, rule: null } : draft;
      if (!(await this.send(() => putQualText(this.code, this.version, sent), JSON.stringify(draft)))) return false;
      this.savedRule = rule;
    }
    return true;
  }

  private async send(request: () => Promise<QualText>, sent?: string): Promise<boolean> {
    if (chosenYear() !== this.year) {
      this.set({ phase: "failed", stopped: true, error: "화면의 평가연도가 바뀌었습니다. 화면을 새로 고쳐 주세요" });
      return false;
    }
    this.set({ phase: "saving" });
    try {
      const text = await request();
      this.version = text.version;
      if (sent !== undefined) this.saved = sent;
      this.set({ phase: this.dirty ? "waiting" : "saved" });
      this.tell.saved(text);
      return true;
    } catch (e) {
      const { status, message } = e as Error & { status?: number };
      this.set({ phase: "failed", stopped: status === 409, error: message });
      return false;
    }
  }

  private set(status: SaveStatus) {
    this.status = status;
    this.tell.status(status);
  }
}
