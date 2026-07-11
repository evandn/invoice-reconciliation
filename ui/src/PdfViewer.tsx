// PDF.js canvas viewer with 0–1000 page-normalized highlight overlays.
// Highlights survive zoom because overlay geometry is a fraction of the
// canvas, recomputed on every render (spec §4 Stage 7).

import * as pdfjsLib from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";

pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl;

export interface Highlight {
  page: number; // 1-based
  bbox: [number, number, number, number]; // 0–1000 normalized
}

export function PdfViewer({
  batch,
  member,
  highlight,
}: {
  batch: string;
  member: string;
  highlight: Highlight | null;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [doc, setDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1.2);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setDoc(null);
    pdfjsLib
      .getDocument(api.pdfUrl(batch, member))
      .promise.then((d) => {
        if (!cancelled) setDoc(d);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [batch, member]);

  // Field click → page jump: follow the highlight's page whenever it changes.
  useEffect(() => {
    if (highlight) setPage(highlight.page);
  }, [highlight]);

  useEffect(() => {
    if (!doc || !canvasRef.current) return;
    let cancelled = false;
    doc.getPage(Math.min(page, doc.numPages)).then((p) => {
      if (cancelled || !canvasRef.current) return;
      const viewport = p.getViewport({ scale: zoom });
      const canvas = canvasRef.current;
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      setSize({ w: viewport.width, h: viewport.height });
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

  const showBox = highlight !== null && highlight.page === page && size !== null;
  const box = showBox
    ? {
        left: (highlight.bbox[0] / 1000) * size.w,
        top: (highlight.bbox[1] / 1000) * size.h,
        width: Math.max(8, ((highlight.bbox[2] - highlight.bbox[0]) / 1000) * size.w),
        height: Math.max(8, ((highlight.bbox[3] - highlight.bbox[1]) / 1000) * size.h),
      }
    : null;

  return (
    <div className="pdf-viewer">
      <div className="pdf-toolbar">
        <button onClick={() => setPage((p) => Math.max(1, p - 1))}>◀</button>
        <span>
          page {page} / {doc?.numPages ?? "…"}
        </span>
        <button
          onClick={() => setPage((p) => Math.min(doc?.numPages ?? p, p + 1))}
        >
          ▶
        </button>
        <button onClick={() => setZoom((z) => Math.max(0.5, z - 0.2))}>−</button>
        <span>{Math.round(zoom * 100)}%</span>
        <button onClick={() => setZoom((z) => Math.min(4, z + 0.2))}>+</button>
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
      <div className="pdf-canvas-wrap">
        <canvas ref={canvasRef} />
        {box && <div className="highlight" style={box} />}
      </div>
    </div>
  );
}
