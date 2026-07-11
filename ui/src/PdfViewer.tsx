// PDF.js canvas viewer with:
// - 0–1000 page-normalized highlight overlays (orange = the PDF's own value,
//   blue dashed = where the *Excel* value appears), zoom-stable
// - a selectable transparent text layer built from pipeline tokens, so text
//   is copyable on digital PDFs *and* scans (macOS-Preview style)
// - HiDPI rendering and scroll-to-highlight

import * as pdfjsLib from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { api, PdfToken } from "./api";

pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;

export interface Highlight {
  page: number; // 1-based
  bbox: [number, number, number, number]; // 0–1000 normalized
  kind: "pdf" | "excel";
}

const HIGHLIGHT_PAD = 5; // px breathing room so the border never covers glyphs

function boxStyle(
  bbox: [number, number, number, number],
  size: { w: number; h: number },
  pad = 0,
) {
  return {
    left: (bbox[0] / 1000) * size.w - pad,
    top: (bbox[1] / 1000) * size.h - pad,
    width: Math.max(8, ((bbox[2] - bbox[0]) / 1000) * size.w) + 2 * pad,
    height: Math.max(8, ((bbox[3] - bbox[1]) / 1000) * size.h) + 2 * pad,
  };
}

export function PdfViewer({
  batch,
  member,
  highlights,
}: {
  batch: string;
  member: string;
  highlights: Highlight[];
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [doc, setDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [tokens, setTokens] = useState<PdfToken[]>([]);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1.2);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setDoc(null);
    setTokens([]);
    pdfjsLib
      .getDocument(api.pdfUrl(batch, member))
      .promise.then((d) => {
        if (!cancelled) setDoc(d);
      })
      .catch(() => {});
    api
      .tokens(batch, member)
      .then((t) => {
        if (!cancelled) setTokens(t);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [batch, member]);

  const primary = highlights.find((h) => h.kind === "pdf") ?? highlights[0] ?? null;

  // Field click → page jump to the primary highlight.
  useEffect(() => {
    if (primary) setPage(primary.page);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [primary?.page, primary?.bbox.join(",")]);

  useEffect(() => {
    if (!doc || !canvasRef.current) return;
    let cancelled = false;
    doc.getPage(Math.min(page, doc.numPages)).then((p) => {
      if (cancelled || !canvasRef.current) return;
      // Render at devicePixelRatio so the canvas is crisp under Windows
      // display scaling; CSS size stays at the logical zoom.
      const dpr = window.devicePixelRatio || 1;
      const viewport = p.getViewport({ scale: zoom * dpr });
      const canvas = canvasRef.current;
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      canvas.style.width = `${viewport.width / dpr}px`;
      canvas.style.height = `${viewport.height / dpr}px`;
      setSize({ w: viewport.width / dpr, h: viewport.height / dpr });
      void p.render({
        canvas,
        canvasContext: canvas.getContext("2d")!,
        viewport,
      }).promise;
    });
    return () => {
      cancelled = true;
    };
  }, [doc, page, zoom]);

  const visible = size
    ? highlights
        .filter((h) => h.page === page)
        .map((h) => ({ h, style: boxStyle(h.bbox, size, HIGHLIGHT_PAD) }))
    : [];
  const primaryStyle = visible.find((v) => v.h === primary)?.style ?? visible[0]?.style;

  // Bring the primary highlight into view whenever it lands off-screen.
  useEffect(() => {
    const wrap = wrapRef.current;
    if (!wrap || !primaryStyle) return;
    wrap.scrollTo({
      top: Math.max(0, primaryStyle.top + primaryStyle.height / 2 - wrap.clientHeight / 2),
      left: Math.max(0, primaryStyle.left + primaryStyle.width / 2 - wrap.clientWidth / 2),
      behavior: "smooth",
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [primaryStyle?.left, primaryStyle?.top, page, size?.w]);

  const pageTokens = size ? tokens.filter((t) => t.page === page) : [];

  return (
    <div className="pdf-viewer">
      <div className="pdf-toolbar">
        <button onClick={() => setPage((p) => Math.max(1, p - 1))}>◀</button>
        <span>
          page {page} / {doc?.numPages ?? "…"}
        </span>
        <button onClick={() => setPage((p) => Math.min(doc?.numPages ?? p, p + 1))}>
          ▶
        </button>
        <button onClick={() => setZoom((z) => Math.max(0.5, z - 0.2))}>−</button>
        <span>{Math.round(zoom * 100)}%</span>
        <button onClick={() => setZoom((z) => Math.min(4, z + 0.2))}>+</button>
        {highlights.some((h) => h.kind === "excel") && (
          <span className="legend">
            <span className="legend-box pdf" /> PDF value
            <span className="legend-box excel" /> Excel value in PDF
          </span>
        )}
        {doc && doc.numPages > 1 && (
          <span className="thumbs">
            {Array.from({ length: doc.numPages }, (_, i) => (
              <button
                key={i}
                className={page === i + 1 ? "active" : ""}
                onClick={() => setPage(i + 1)}
              >
                {i + 1}
              </button>
            ))}
          </span>
        )}
      </div>
      <div className="pdf-canvas-wrap" ref={wrapRef}>
        <canvas ref={canvasRef} />
        {size && (
          <div className="text-layer" style={{ width: size.w, height: size.h }}>
            {pageTokens.map((t, i) => {
              const s = boxStyle(t.bbox, size);
              return (
                <span
                  key={i}
                  style={{ ...s, fontSize: Math.max(6, s.height * 0.85) }}
                >
                  {t.text}
                </span>
              );
            })}
          </div>
        )}
        {visible.map(({ h, style }, i) => (
          <div key={i} className={`highlight ${h.kind}`} style={style} />
        ))}
      </div>
    </div>
  );
}
