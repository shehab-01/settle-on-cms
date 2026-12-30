"use client";

import * as React from "react";
import { mergeAttributes, Node, type Editor, type JSONContent } from "@tiptap/core";
import { Bold } from "@tiptap/extension-bold";
import { Document } from "@tiptap/extension-document";
import { HardBreak } from "@tiptap/extension-hard-break";
import { BulletList, ListItem, ListKeymap, OrderedList } from "@tiptap/extension-list";
import { Paragraph } from "@tiptap/extension-paragraph";
import { Table, TableCell, TableHeader, TableRow } from "@tiptap/extension-table";
import { Text } from "@tiptap/extension-text";
import { Dropcursor, Gapcursor, Placeholder, TrailingNode, UndoRedo } from "@tiptap/extensions";
import { EditorContent, useEditor, useEditorState } from "@tiptap/react";

import { cleanPasted, WORD_ITEM } from "@/components/qualitative/pasted";
import { qualImageUrl, uploadQualImage } from "@/lib/api/qualitative";
import { cn } from "@/lib/utils";

const MAX_WIDTH = 1200;
const MAX_IMAGE_MB = 5;
const [MAX_ROWS, MAX_COLS] = [10, 8];

/** A picture is stored on the server; the text only names it. One from another program has no name and is left out. */
const Picture = Node.create({
  name: "image",
  group: "top",
  atom: true,
  addAttributes: () => ({
    id: {
      default: null,
      parseHTML: (el) => el.getAttribute("data-picture"),
      renderHTML: ({ id }) => ({ "data-picture": id, src: qualImageUrl(id) }),
    },
  }),
  parseHTML: () => [{ tag: "img[data-picture]" }],
  renderHTML: ({ HTMLAttributes }) => ["img", mergeAttributes(HTMLAttributes, { alt: "" })],
});

const EXTENSIONS = [
  // tables and pictures stand between the paragraphs, never inside a cell or a list
  Document.extend({ content: "(block | top)+" }),
  Paragraph,
  Text,
  Bold,
  HardBreak,
  BulletList,
  OrderedList,
  ListItem,
  ListKeymap,
  Table.extend({ group: "top" }),
  TableRow,
  TableHeader,
  TableCell,
  Picture,
  UndoRedo,
  Gapcursor,
  Dropcursor,
  TrailingNode, // a line to go on writing on after a table
  Placeholder.configure({ placeholder: "이 지표의 실적을 개조식으로 적어 주세요. 표가 필요하면 위에서 삽입하세요." }),
];

/** The text without the empty lines at its end, which come and go by themselves. */
function textOf(editor: Editor): JSONContent {
  const content = [...(editor.getJSON().content ?? [])];
  while (content.length && content.at(-1)!.type === "paragraph" && !content.at(-1)!.content) content.pop();
  return { type: "doc", content };
}

/** A letter, a table or a picture. */
function hasContent(node: JSONContent): boolean {
  return node.type === "table" || node.type === "image" || !!node.text?.trim() || !!node.content?.some(hasContent);
}

export type Written = { doc: JSONContent; chars: number; filled: boolean };

const written = (editor: Editor): Written => {
  const doc = textOf(editor);
  return { doc, chars: editor.getText().replace(/\s/g, "").length, filled: hasContent(doc) };
};

/** Pasted: from another program only 표, 목록, 굵게 and 문단 stay, and without a 표 or 목록 only the words. */
function onPaste(view: Editor["view"], event: ClipboardEvent): boolean {
  const data = event.clipboardData;
  if (!data) return false; // the call of pasteText below
  const html = data.getData("text/html");
  if (!html) return !data.getData("text/plain"); // only a file: pictures go in with the button
  if (html.includes("data-pm-slice")) return false; // from this editor
  const body = new DOMParser().parseFromString(html, "text/html").body;
  if (body.querySelectorAll("td, th").length > 1 || body.querySelector(`li, ${WORD_ITEM}`)) return false;
  const text = data.getData("text/plain").replace(/\r?\n$/, "");
  return view.pasteText(text);
}

/** Put a table or a picture after what the cursor is in; an empty line makes room for it. */
function insertTop(editor: Editor, node: JSONContent) {
  const { $from } = editor.state.selection;
  const block = $from.depth ? $from.node(1) : $from.nodeAfter;
  const start = $from.depth ? $from.before(1) : $from.pos;
  const end = start + (block?.nodeSize ?? 0);
  const empty = block?.type.name === "paragraph" && block.childCount === 0;
  const at = empty ? { from: start, to: end } : end;
  editor.chain().focus().insertContentAt(at, node).run();
}

function tableOf(rows: number, cols: number): JSONContent {
  const cell = (head: boolean): JSONContent => ({
    type: head ? "tableHeader" : "tableCell",
    content: [head ? { type: "paragraph", content: [{ type: "text", text: "제목" }] } : { type: "paragraph" }],
  });
  return {
    type: "table",
    content: Array.from({ length: rows }, (_, r) => ({
      type: "tableRow",
      content: Array.from({ length: cols }, () => cell(r === 0)),
    })),
  };
}

/** Drawn again at most 1200 pixels wide, which also leaves out what a camera wrote into the file (place, time). */
async function smaller(file: File): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.min(1, MAX_WIDTH / image.naturalWidth);
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, file.type, 0.9));
    if (!blob) throw new Error();
    return blob;
  } catch {
    throw new Error("그림을 읽지 못했습니다. PNG 또는 JPG 그림인지 확인하세요");
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** 실적 서술: a small editor with only what the report can print (WO-33, 3). */
export function QualEditor({
  doc,
  disabled,
  onReady,
  onChange,
  onBlur,
}: {
  /** the text to start with */
  doc: JSONContent;
  disabled: boolean;
  /** the text as the editor has it, before anything is changed */
  onReady: (w: Written) => void;
  onChange: (w: Written) => void;
  onBlur: () => void;
}) {
  const editor = useEditor({
    extensions: EXTENSIONS,
    content: doc,
    editable: !disabled,
    immediatelyRender: false,
    editorProps: {
      attributes: { class: "qual-text", role: "textbox", "aria-multiline": "true", "aria-label": "실적 서술" },
      handlePaste: onPaste,
      handleDrop: (_, event) => !!event.dataTransfer?.files.length, // a file dropped here is not opened by the browser
      transformPastedHTML: (html) => (html.includes("data-pm-slice") ? html : cleanPasted(html)),
    },
    onCreate: ({ editor: e }) => onReady(written(e)),
    onUpdate: ({ editor: e }) => onChange(written(e)),
    onBlur,
  });

  React.useEffect(() => {
    editor?.setEditable(!disabled, false);
  }, [editor, disabled]);

  return (
    <div className={cn(disabled && "opacity-50")}>
      {editor && <Toolbar editor={editor} disabled={disabled} />}
      <EditorContent editor={editor} />
    </div>
  );
}

const tool =
  "rounded-md border border-slate-200 bg-white px-2 py-1 text-[12px] font-semibold text-slate-700 hover:text-blue disabled:cursor-not-allowed disabled:opacity-40";

function Toolbar({ editor, disabled }: { editor: Editor; disabled: boolean }) {
  const [rows, setRows] = React.useState(3);
  const [cols, setCols] = React.useState(3);
  const [message, setMessage] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const picker = React.useRef<HTMLInputElement>(null);
  const on = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      bold: e.isActive("bold"),
      list: e.isActive("bulletList"),
      sink: e.can().sinkListItem("listItem"),
      lift: e.can().liftListItem("listItem"),
      table: e.isActive("table"),
    }),
  });

  async function addPicture(file: File) {
    setMessage(null);
    if (!/^image\/(png|jpeg)$/.test(file.type)) return setMessage("PNG 또는 JPG 그림만 넣을 수 있습니다");
    if (file.size > MAX_IMAGE_MB * 1024 * 1024) return setMessage(`그림은 ${MAX_IMAGE_MB}MB까지 넣을 수 있습니다`);
    setBusy(true);
    try {
      const id = await uploadQualImage(await smaller(file), file.name);
      if (!editor.isDestroyed) insertTop(editor, { type: "image", attrs: { id } });
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "그림을 넣지 못했습니다");
    } finally {
      setBusy(false);
    }
  }

  const button = (label: React.ReactNode, run: () => void, enabled: boolean, pressed?: boolean) => (
    <button
      type="button"
      onMouseDown={(e) => e.preventDefault()} // the cursor stays in the text
      onClick={run}
      disabled={disabled || !enabled}
      aria-pressed={pressed}
      className={cn(tool, pressed && "border-blue bg-blue-lt text-blue")}
    >
      {label}
    </button>
  );
  const size = (label: string, value: number, max: number, set: (n: number) => void) => (
    <label className="flex items-center gap-1 text-[12px] font-medium text-slate-500">
      {label}
      <input
        type="number"
        min={1}
        max={max}
        value={value || ""}
        disabled={disabled}
        onChange={(e) => set(Math.min(max, Math.max(0, Math.trunc(Number(e.target.value)))))}
        className="w-12 rounded-md border border-slate-200 bg-white px-1.5 py-1 text-[12px] text-slate-800"
      />
    </label>
  );
  const line = <span className="h-5 w-px bg-slate-200" />;
  const chain = () => editor.chain().focus();

  return (
    <div className="sticky top-0 z-10 rounded-t-lg border border-b-0 border-slate-200 bg-slate-50 p-2">
      <div className="flex flex-wrap items-center gap-1.5">
        {button(<><b>B</b> 굵게</>, () => chain().toggleBold().run(), true, on.bold)}
        {button("• 목록", () => chain().toggleBulletList().run(), true, on.list)}
        {button("→ 들여쓰기", () => chain().sinkListItem("listItem").run(), on.sink)}
        {button("← 내어쓰기", () => chain().liftListItem("listItem").run(), on.lift)}
        {line}
        {button(busy ? "넣는 중…" : "🖼 그림", () => picker.current?.click(), !busy)}
        <input
          ref={picker}
          type="file"
          accept="image/png,image/jpeg"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) void addPicture(file);
          }}
        />
        {line}
        {size("행", rows, MAX_ROWS, setRows)}
        {size("열", cols, MAX_COLS, setCols)}
        {button("표 삽입", () => insertTop(editor, tableOf(rows || 1, cols || 1)), true)}
        {line}
        {button("행 추가", () => chain().addRowAfter().run(), on.table)}
        {button("행 삭제", () => (editor.can().deleteRow() ? chain().deleteRow().run() : chain().deleteTable().run()), on.table)}
        {button("열 추가", () => chain().addColumnAfter().run(), on.table)}
        {button("열 삭제", () => (editor.can().deleteColumn() ? chain().deleteColumn().run() : chain().deleteTable().run()), on.table)}
      </div>
      {message && <div role="alert" className="mt-1.5 text-[11.5px] font-semibold text-red">{message}</div>}
    </div>
  );
}
