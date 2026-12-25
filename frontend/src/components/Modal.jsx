import { useEffect } from "react";
import { X } from "lucide-react";

const SIZES = { md: "max-w-lg", lg: "max-w-2xl", xl: "max-w-4xl" };

export default function Modal({ title, onClose, children, wide = false, size, locked = false }) {
  const width = SIZES[size ?? (wide ? "lg" : "md")];

  useEffect(() => {
    if (locked) return undefined;
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, locked]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4"
      onMouseDown={(event) => !locked && event.target === event.currentTarget && onClose()}
    >
      <div role="dialog" aria-modal="true" aria-label={title}
        className={`mt-12 w-full rounded-xl bg-white shadow-xl ${width}`}>
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded p-1 text-slate-400 hover:bg-slate-100">
            <X size={18} />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}