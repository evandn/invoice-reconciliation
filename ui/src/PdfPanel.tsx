// Right panel: continuous PDF viewer (PDF.js).
// - Every page scrolls in one column; pages render lazily around the viewport.
// - Native text selection is PDF.js's own TextLayer, untouched — except on
//   garbled pages, where the incoherent native layer is suppressed and the
//   OCR layer is the only selectable text.
// - Supplemental OCR text renders one span per OCR LINE (single-space word
//   joins, scaled to the line box) so copied text reads like native text.
// - All four field boxes show at once in their consistent colors; the active
//   field is emphasized and scrolled to; dashed yellow boxes mark every place
//   the Excel value appears (mismatch forensics).

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Eye,
  EyeOff,
  Minus,
  Plus,
  RotateCw,
  Search,
  X,
} from "lucide-react";
import * as pdfjsLib from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Button } from "@/components/ui/button";
import { Hint } from "@/components/ui/hint";
import { Input } from "@/components/ui/input";
import { shortcut } from "@/lib/utils";
import { api, Bbox, Field, FIELD_META, FIELDS, PageKind, PdfToken } from "./api";

pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;

export interface Highlight {
  page: number; // 1-based
  bbox: Bbox;
  kind: "field" | "excel" | "search";
  field: Field | null;
  active: boolean;
}

/** One searchable stretch of text with its page-normalized box — native
 * text items plus the supplemental OCR lines. */
interface SearchEntry {
  page: number;
  text: string;
  bbox: Bbox;
}

function searchMatches(entries: SearchEntry[], query: string): { page: number; bbox: Bbox }[] {
  const needle = query.trim().toLowerCase();
  if (needle.length < 2) return [];
  const out: { page: number; bbox: Bbox }[] = [];
  for (const entry of entries) {
    const hay = entry.text.toLowerCase();
    let index = hay.indexOf(needle);
    while (index !== -1 && out.length < 500) {
      const [x0, y0, x1, y1] = entry.bbox;
      const width = x1 - x0;
      // Approximate the substring's box by character fraction.
      out.push({
        page: entry.page,
        bbox: [
          Math.round(x0 + (width * index) / hay.length),
          y0,
          Math.round(x0 + (width * (index + needle.length)) / hay.length),
          y1,
        ],
      });
      index = hay.indexOf(needle, index + 1);
    }
  }
  return out.sort((a, b) => a.page - b.page || a.bbox[1] - b.bbox[1] || a.bbox[0] - b.bbox[0]);
}

export interface JumpTarget {
  page: number;
  bbox: Bbox;
  seq: number; // bump to re-trigger scrolling to the same box
}

interface PageDim {
  width: number;
  height: number;
}

const PAGE_GAP = 12;
const ZOOM_MIN = 0.4;
const ZOOM_MAX = 4;

function highlightStyle(h: Highlight, dim: PageDim, scale: number) {
  const w = dim.width * scale;
  const ht = dim.height * scale;
  const isSearch = h.kind.startsWith("search");
  const padX = isSearch ? 1 : 5;
  const padY = isSearch ? 1 : 4;
  return {
    left: (h.bbox[0] / 1000) * w - padX,
    top: (h.bbox[1] / 1000) * ht - padY,
    width: Math.max(6, ((h.bbox[2] - h.bbox[0]) / 1000) * w) + 2 * padX,
    height: Math.max(6, ((h.bbox[3] - h.bbox[1]) / 1000) * ht) + 2 * padY,
  };
}

/** One OCR line as a single selectable span: words keep their single spaces
 * (native-like copy), and the rendered text is scaled to span exactly the
 * detected line box. */
function OcrLine({ token, w, h }: { token: PdfToken; w: number; h: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [scaleX, setScaleX] = useState(1);
  const left = (token.bbox[0] / 1000) * w;
  const top = (token.bbox[1] / 1000) * h;
  const targetWidth = Math.max(2, ((token.bbox[2] - token.bbox[0]) / 1000) * w);
  const fontSize = Math.max(6, ((token.bbox[3] - token.bbox[1]) / 1000) * h * 0.82);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    // offsetWidth ignores transforms — safe to measure the natural width.
    const natural = el.offsetWidth;
    setScaleX(natural > 0 ? targetWidth / natural : 1);
  }, [token.text, targetWidth, fontSize]);

  return (
    <span
      ref={ref}
      style={{ left, top, fontSize, transform: `scaleX(${scaleX})` }}
    >
      {token.text}
    </span>
  );
}

function PageView({
  doc,
  pageNo,
  kind,
  dim,
  scale,
  shouldRender,
  tokens,
  highlights,
}: {
  doc: pdfjsLib.PDFDocumentProxy;
  pageNo: number;
  kind: PageKind;
  dim: PageDim;
  scale: number;
  shouldRender: boolean;
  tokens: PdfToken[];
  highlights: Highlight[];
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  const [rendered, setRendered] = useState(false);

  useEffect(() => {
    if (!shouldRender) return;
    let cancelled = false;
    let renderTask: ReturnType<pdfjsLib.PDFPageProxy["render"]> | null = null;
    let textLayer: pdfjsLib.TextLayer | null = null;
    void doc.getPage(pageNo).then((page) => {
      if (cancelled || !canvasRef.current) return;
      const dpr = window.devicePixelRatio || 1;
      const viewport = page.getViewport({ scale: scale * dpr });
      const canvas = canvasRef.current;
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      renderTask = page.render({
        canvas,
        canvasContext: canvas.getContext("2d")!,
        viewport,
      });
      renderTask.promise
        .then(() => {
          if (!cancelled) setRendered(true);
        })
        .catch(() => {});
      const textDiv = textRef.current;
      // Native selection stays native — except garbled layers, whose text is
      // gibberish: those pages rely on the OCR layer alone.
      if (textDiv && kind === "text") {
        textDiv.replaceChildren();
        textDiv.style.setProperty("--scale-factor", String(scale));
        textLayer = new pdfjsLib.TextLayer({
          textContentSource: page.streamTextContent(),
          container: textDiv,
          viewport: page.getViewport({ scale }),
        });
        textLayer.render().catch(() => {});
      }
    });
    return () => {
      cancelled = true;
      renderTask?.cancel();
      textLayer?.cancel();
      setRendered(false);
    };
  }, [doc, pageNo, scale, shouldRender, kind]);

  const w = dim.width * scale;
  const h = dim.height * scale;
  return (
    <div
      className="relative bg-white shadow-md"
      data-page={pageNo}
      style={{ width: w, height: h, marginBottom: PAGE_GAP }}
    >
      {shouldRender ? (
        <>
          <canvas
            ref={canvasRef}
            className="absolute inset-0 block"
            style={{ width: w, height: h }}
          />
          {kind === "text" && <div ref={textRef} className="textLayer" />}
          <div className="ocr-layer">
            {tokens.map((t, i) => (
              <OcrLine key={i} token={t} w={w} h={h} />
            ))}
          </div>
          {rendered &&
            highlights.map((hl, i) => (
              <div
                key={i}
                className={`hl ${hl.kind} ${hl.active ? "active" : ""}`}
                style={{
                  ...highlightStyle(hl, dim, scale),
                  ...(hl.kind === "field" && hl.field
                    ? ({ "--hl-color": FIELD_META[hl.field].color } as React.CSSProperties)
                    : {}),
                }}
              />
            ))}
        </>
      ) : (
        <div className="absolute inset-0 bg-white" />
      )}
    </div>
  );
}

export function PdfPanel({
  batch,
  member,
  pdfName,
  highlights,
  jump,
}: {
  batch: string;
  member: string;
  pdfName: string;
  highlights: Highlight[];
  jump: JumpTarget | null;
}) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [doc, setDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [dims, setDims] = useState<PageDim[]>([]);
  const [zoom, setZoom] = useState(1); // multiplier over fit-width
  const [panelWidth, setPanelWidth] = useState(720);
  const [currentPage, setCurrentPage] = useState(1);
  const [range, setRange] = useState<[number, number]>([1, 2]);
  const [nativeEntries, setNativeEntries] = useState<SearchEntry[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchIndex, setSearchIndex] = useState(0);
  // Momentary peek behind the boxes — never a sticky preference (see the
  // reset effect below).
  const [boxesHidden, setBoxesHidden] = useState(false);
  // Load failure (corrupt/zero-byte/missing PDF) + a nonce the Retry button
  // bumps to re-run the load effect.
  const [loadError, setLoadError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState(0);

  const tokensQuery = useQuery({
    queryKey: ["tokens", batch, member],
    queryFn: () => api.tokens(batch, member),
    staleTime: Infinity,
  });
  const tokens = useMemo(
    () => tokensQuery.data?.tokens ?? [],
    [tokensQuery.data],
  );
  const pageKinds = useMemo(() => {
    const kinds = new Map<number, PageKind>();
    for (const page of tokensQuery.data?.pages ?? []) kinds.set(page.page, page.kind);
    return kinds;
  }, [tokensQuery.data]);

  // Find-in-PDF: native items (garbled pages excluded — their text is
  // gibberish) plus the supplemental OCR lines, so scans and logos are
  // searchable too.
  const searchCorpus = useMemo<SearchEntry[]>(
    () => [
      ...nativeEntries.filter((e) => pageKinds.get(e.page) !== "garbled"),
      ...tokens.map((t) => ({ page: t.page, text: t.text, bbox: t.bbox })),
    ],
    [nativeEntries, tokens, pageKinds],
  );
  const matches = useMemo(
    () => searchMatches(searchCorpus, searchQuery),
    [searchCorpus, searchQuery],
  );
  useEffect(() => setSearchIndex(0), [searchQuery]);
  // Native-viewer behaviour: only the current match is highlighted (yellow);
  // stepping through moves the single highlight to the next hit.
  const searchHighlights = useMemo<Highlight[]>(() => {
    const m = matches[searchIndex];
    return m
      ? [{ page: m.page, bbox: m.bbox, kind: "search" as const, field: null, active: false }]
      : [];
  }, [matches, searchIndex]);

  useEffect(() => {
    let cancelled = false;
    setDoc(null);
    setDims([]);
    setCurrentPage(1);
    setRange([1, 2]);
    setNativeEntries([]);
    setSearchQuery("");
    setSearchIndex(0);
    setLoadError(null);
    const task = pdfjsLib.getDocument(api.pdfUrl(batch, member));
    void task.promise
      .then(async (loaded) => {
        if (cancelled) return;
        const sizes: PageDim[] = [];
        const entries: SearchEntry[] = [];
        for (let p = 1; p <= loaded.numPages; p++) {
          const page = await loaded.getPage(p);
          const vp = page.getViewport({ scale: 1 });
          sizes.push({ width: vp.width, height: vp.height });
          // Native text items become the search corpus (OCR lines join it
          // from the tokens query — logos, scans, garbled pages).
          const content = await page.getTextContent();
          for (const item of content.items) {
            if (!("str" in item) || !item.str.trim()) continue;
            const tx = pdfjsLib.Util.transform(vp.transform, item.transform);
            const fontHeight = Math.hypot(tx[2], tx[3]);
            const x = tx[4];
            const yTop = tx[5] - fontHeight;
            entries.push({
              page: p,
              text: item.str,
              bbox: [
                Math.max(0, Math.round((x / vp.width) * 1000)),
                Math.max(0, Math.round((yTop / vp.height) * 1000)),
                Math.min(1000, Math.round(((x + item.width) / vp.width) * 1000)),
                Math.min(1000, Math.round((tx[5] / vp.height) * 1000)),
              ],
            });
          }
        }
        if (cancelled) return;
        setDoc(loaded);
        setDims(sizes);
        setNativeEntries(entries);
      })
      .catch((err: unknown) => {
        // A cancelled/destroyed load rejects too — ignore those; surface only
        // a genuine failure so the panel can offer a retry instead of spinning.
        if (!cancelled) setLoadError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
      void task.destroy();
    };
  }, [batch, member, reloadNonce]);

  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    // Floor to whole pixels so sub-pixel resize reports can't ping-pong.
    const observer = new ResizeObserver(() => setPanelWidth(Math.floor(el.clientWidth)));
    observer.observe(el);
    setPanelWidth(Math.floor(el.clientWidth));
    return () => observer.disconnect();
  }, []);

  const maxPageWidth = useMemo(() => Math.max(1, ...dims.map((d) => d.width)), [dims]);
  const scale = ((panelWidth - 28) / maxPageWidth) * zoom;

  const pageTops = useMemo(() => {
    const tops: number[] = [];
    let y = 0;
    for (const dim of dims) {
      tops.push(y);
      y += dim.height * scale + PAGE_GAP;
    }
    return tops;
  }, [dims, scale]);

  const updateVisibility = useCallback(() => {
    const el = scrollRef.current;
    if (!el || pageTops.length === 0) return;
    const top = el.scrollTop;
    const bottom = top + el.clientHeight;
    let first = 0;
    let last = 0;
    for (let i = 0; i < pageTops.length; i++) {
      const pageBottom = pageTops[i] + dims[i].height * scale;
      if (pageBottom >= top && first === 0 && pageTops[i] <= bottom) first = i + 1;
      if (pageTops[i] <= bottom) last = i + 1;
    }
    if (first === 0) first = 1;
    setRange([Math.max(1, first - 1), Math.min(dims.length, last + 1)]);
    const mid = top + el.clientHeight * 0.35;
    let current = 1;
    for (let i = 0; i < pageTops.length; i++) if (pageTops[i] <= mid) current = i + 1;
    setCurrentPage(current);
  }, [pageTops, dims, scale]);

  useEffect(updateVisibility, [updateVisibility]);

  const scrollToBbox = useCallback(
    (page: number, bbox: Bbox) => {
      const el = scrollRef.current;
      if (!el || pageTops.length < page) return;
      const dim = dims[page - 1];
      const y =
        pageTops[page - 1] +
        ((bbox[1] + bbox[3]) / 2 / 1000) * dim.height * scale -
        el.clientHeight / 2;
      const x =
        ((bbox[0] + bbox[2]) / 2 / 1000) * dim.width * scale - el.clientWidth / 2;
      el.scrollTo({ top: Math.max(0, y), left: Math.max(0, x), behavior: "smooth" });
    },
    [pageTops, dims, scale],
  );

  useEffect(() => {
    if (jump) scrollToBbox(jump.page, jump.bbox);
  }, [jump, scrollToBbox]);

  // Follow the current search match.
  useEffect(() => {
    if (!searchQuery.trim()) return;
    const match = matches[searchIndex];
    if (match) scrollToBbox(match.page, match.bbox);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [matches, searchIndex]);

  const stepSearch = useCallback(
    (delta: number) => {
      if (matches.length === 0) return;
      setSearchIndex((i) => (i + delta + matches.length) % matches.length);
    },
    [matches.length],
  );

  // Ctrl/Cmd+F focuses find-in-PDF (a real viewer owns its find bar).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "f") {
        e.preventDefault();
        searchInputRef.current?.focus();
        searchInputRef.current?.select();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Ctrl/Cmd + wheel zoom, plus the +/− keyboard shortcut relayed by App.
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    const clampZoom = (z: number) => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, z));
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      setZoom((z) => clampZoom(z * (e.deltaY < 0 ? 1.1 : 1 / 1.1)));
    };
    const onZoomKey = (e: Event) => {
      const dir = (e as CustomEvent<number>).detail;
      setZoom((z) => clampZoom(z * (dir > 0 ? 1.2 : 1 / 1.2)));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    window.addEventListener("recon:zoom", onZoomKey);
    return () => {
      el.removeEventListener("wheel", onWheel);
      window.removeEventListener("recon:zoom", onZoomKey);
    };
  }, []);

  const locatedFields = useMemo(
    () =>
      new Set(
        highlights.filter((h) => h.kind === "field" && h.field).map((h) => h.field),
      ),
    [highlights],
  );

  // Hiding the boxes is a temporary look behind them: any fresh spreadsheet
  // selection (new highlights) or re-click (new jump) brings them back.
  useEffect(() => setBoxesHidden(false), [highlights, jump]);

  // PDF type, mirroring the backend route (routing.route_from_kinds): a single
  // coherent text page makes the document digital; text-but-incoherent is
  // garbled; no text at all is a scan.
  const pdfType = useMemo<string | null>(() => {
    const kinds = new Set(pageKinds.values());
    if (kinds.size === 0) return null;
    if (kinds.has("text")) return "Digital";
    if (kinds.has("garbled")) return "Garbled";
    return "Scanned";
  }, [pageKinds]);

  return (
    <section className="flex h-full min-h-0 flex-col bg-muted/60">
      <header className="flex h-11 items-center gap-2.5 border-b bg-card px-3">
        <span
          className="min-w-0 flex-1 truncate text-[13px] text-foreground"
          title={member}
        >
          {pdfName}
        </span>
        <span className="relative flex items-center">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            ref={searchInputRef}
            type="text"
            placeholder="Search"
            className="h-8 w-44 pl-8 pr-8 text-[13px]"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            title="Find text anywhere in this invoice"
            onKeyDown={(e) => {
              if (e.key === "Enter") stepSearch(e.shiftKey ? -1 : 1);
              if (e.key === "Escape") {
                setSearchQuery("");
                (e.target as HTMLInputElement).blur();
              }
            }}
            aria-label="Search in PDF"
          />
          {searchQuery ? (
            <button
              className="absolute right-1.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              onClick={() => setSearchQuery("")}
              title="Clear"
            >
              <X className="size-3" />
            </button>
          ) : (
            <kbd className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 select-none rounded border bg-muted px-1 text-[10px] font-medium text-muted-foreground/80">
              {shortcut("F")}
            </kbd>
          )}
        </span>
        {searchQuery.trim().length >= 2 && (
          <span className="flex items-center gap-0.5 whitespace-nowrap text-xs tabular-nums text-muted-foreground">
            {matches.length > 0 ? `${searchIndex + 1}/${matches.length}` : "0 found"}
            <Button
              variant="ghost"
              size="icon"
              className="size-5"
              disabled={matches.length === 0}
              onClick={() => stepSearch(-1)}
              title="Previous match (Shift+Enter)"
            >
              <ChevronUp className="size-3" />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="size-5"
              disabled={matches.length === 0}
              onClick={() => stepSearch(1)}
              title="Next match (Enter)"
            >
              <ChevronDown className="size-3" />
            </Button>
          </span>
        )}
        <span className="whitespace-nowrap text-xs text-muted-foreground">
          {currentPage} / {dims.length || "…"}
        </span>
        <span className="flex items-center gap-0.5">
          <Button
            variant="outline"
            size="icon"
            className="size-6"
            onClick={() => setZoom((z) => Math.max(ZOOM_MIN, z / 1.2))}
            title="Zoom out"
          >
            <Minus className="size-3" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-6 px-2 text-xs tabular-nums"
            onClick={() => setZoom(1)}
            title="Fit width"
          >
            {Math.round(zoom * 100)}%
          </Button>
          <Button
            variant="outline"
            size="icon"
            className="size-6"
            onClick={() => setZoom((z) => Math.min(ZOOM_MAX, z * 1.2))}
            title="Zoom in"
          >
            <Plus className="size-3" />
          </Button>
        </span>
      </header>
      <div className="flex flex-wrap gap-x-3.5 gap-y-0.5 border-b bg-card px-3 py-1 text-[11px] text-muted-foreground">
        {FIELDS.map((f: Field) => {
          const located = locatedFields.has(f);
          return (
            <Hint
              key={f}
              tip={
                located
                  ? `A box in this color outlines the ${FIELD_META[f].label.toLowerCase()} in the invoice below`
                  : `The ${FIELD_META[f].label.toLowerCase()} was not found in this invoice`
              }
              render={
                <span
                  className={
                    located
                      ? "flex items-center gap-1.5"
                      : "flex items-center gap-1.5 opacity-40"
                  }
                />
              }
            >
              <span
                className="inline-block h-2.5 w-3.5 rounded-sm border-2"
                style={{ borderColor: FIELD_META[f].color }}
              />
              {FIELD_META[f].label}
            </Hint>
          );
        })}
        {highlights.some((h) => h.kind === "excel") && (
          <Hint
            tip="Dashed boxes mark where the ledger's value shows up in the invoice — handy when the two disagree"
            render={<span className="flex items-center gap-1.5" />}
          >
            <span className="inline-block h-2.5 w-3.5 rounded-sm border-2 border-dashed border-amber-500 bg-amber-400/20" />
            Excel value found here
          </Hint>
        )}
        <div className="ml-auto flex items-center gap-2.5">
          <Hint
            tip={
              boxesHidden
                ? "Show the highlight boxes"
                : "Hide every highlight box to read the values beneath — restored on the next spreadsheet click"
            }
            render={
              <button
                type="button"
                onClick={() => setBoxesHidden((v) => !v)}
                className="flex items-center gap-1 rounded border px-1.5 py-0.5 hover:bg-muted hover:text-foreground"
              />
            }
          >
            {boxesHidden ? <EyeOff className="size-3" /> : <Eye className="size-3" />}
            {boxesHidden ? "Show boxes" : "Hide boxes"}
          </Hint>
          {pdfType && (
            <Hint
              tip={
                pdfType === "Digital"
                  ? "This invoice arrived as a digital file — its text is read straight from the file."
                  : "This invoice arrived as a scanned or photographed image — its text is read from the picture, so values get an extra cross-check."
              }
              render={
                <span className="font-medium uppercase tracking-wide text-muted-foreground/80" />
              }
            >
              {pdfType}
            </Hint>
          )}
        </div>
      </div>
      <div
        ref={scrollRef}
        // scrollbar-gutter keeps clientWidth stable when the vertical
        // scrollbar toggles — without it, fit-width zoom oscillates: wider
        // scale → taller pages → scrollbar appears → narrower width → …
        className="min-h-0 flex-1 overflow-auto overscroll-contain p-3 [scrollbar-gutter:stable]"
        onScroll={updateVisibility}
      >
        <div className="mx-auto w-fit">
          {doc &&
            dims.map((dim, index) => {
              const pageNo = index + 1;
              return (
                <PageView
                  key={pageNo}
                  doc={doc}
                  pageNo={pageNo}
                  kind={pageKinds.get(pageNo) ?? "text"}
                  dim={dim}
                  scale={scale}
                  shouldRender={pageNo >= range[0] && pageNo <= range[1]}
                  tokens={tokens.filter((t) => t.page === pageNo)}
                  highlights={[
                    ...(boxesHidden ? [] : highlights),
                    ...searchHighlights,
                  ].filter((h) => h.page === pageNo)}
                />
              );
            })}
          {!doc &&
            (loadError ? (
              <div className="mx-auto mt-10 max-w-sm rounded-md border border-destructive/40 bg-destructive/5 p-5 text-center">
                <AlertTriangle className="mx-auto size-6 text-destructive" />
                <p className="mt-2 font-medium text-foreground">
                  Couldn't open this invoice
                </p>
                <p className="mt-1 text-xs text-muted-foreground" title={loadError}>
                  The PDF may be missing or damaged.
                </p>
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-3"
                  onClick={() => {
                    setLoadError(null);
                    setReloadNonce((n) => n + 1);
                  }}
                >
                  <RotateCw className="size-3.5" /> Try again
                </Button>
              </div>
            ) : (
              <div className="p-8 text-muted-foreground">Loading {pdfName}…</div>
            ))}
        </div>
      </div>
    </section>
  );
}
