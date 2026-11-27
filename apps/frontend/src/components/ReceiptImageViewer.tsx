import React, { useState } from "react";
import { ZoomIn, ZoomOut, RotateCw, RefreshCw } from "lucide-react";

interface Props {
  fileUrl: string;
  originalFilename: string;
  mimeType: string;
}

export const ReceiptImageViewer: React.FC<Props> = ({ fileUrl, originalFilename, mimeType }) => {
  const [scale, setScale] = useState<number>(1);
  const [rotation, setRotation] = useState<number>(0);

  const zoomIn = () => setScale((prev) => Math.min(prev + 0.25, 3.5));
  const zoomOut = () => setScale((prev) => Math.max(prev - 0.25, 0.5));
  const rotate = () => setRotation((prev) => (prev + 90) % 360);
  const reset = () => {
    setScale(1);
    setRotation(0);
  };

  const isPdf = mimeType.includes("pdf");

  return (
    <div className="flex flex-col h-full bg-slate-900 border border-slate-800 rounded-xl overflow-hidden shadow-inner">
      {/* Viewer Toolbar */}
      <div className="bg-slate-800/90 backdrop-blur px-4 py-2.5 border-b border-slate-700/60 flex items-center justify-between text-slate-300">
        <div className="flex items-center space-x-2 truncate max-w-xs">
          <span className="text-xs font-medium text-slate-400 truncate">{originalFilename}</span>
          <span className="text-[10px] bg-slate-700 px-1.5 py-0.5 rounded text-slate-300 font-mono">
            {Math.round(scale * 100)}%
          </span>
        </div>

        <div className="flex items-center space-x-1">
          <button
            onClick={zoomIn}
            className="p-1.5 rounded hover:bg-slate-700 text-slate-300 hover:text-white transition"
            title="Zoom In"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            onClick={zoomOut}
            className="p-1.5 rounded hover:bg-slate-700 text-slate-300 hover:text-white transition"
            title="Zoom Out"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <button
            onClick={rotate}
            className="p-1.5 rounded hover:bg-slate-700 text-slate-300 hover:text-white transition"
            title="Rotate 90°"
          >
            <RotateCw className="w-4 h-4" />
          </button>
          <button
            onClick={reset}
            className="p-1.5 rounded hover:bg-slate-700 text-slate-300 hover:text-white transition"
            title="Reset View"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Viewer Canvas */}
      <div className="flex-1 overflow-auto p-4 flex items-center justify-center relative min-h-[480px]">
        {isPdf ? (
          <iframe
            src={fileUrl}
            className="w-full h-full border-0 rounded"
            title="PDF Receipt Preview"
          />
        ) : (
          <div
            className="transition-transform duration-150 ease-out flex items-center justify-center"
            style={{
              transform: `scale(${scale}) rotate(${rotation}deg)`,
              transformOrigin: "center center",
            }}
          >
            <img
              src={fileUrl}
              alt="Receipt document"
              className="max-h-[600px] max-w-full rounded shadow-2xl object-contain"
            />
          </div>
        )}
      </div>
    </div>
  );
};
