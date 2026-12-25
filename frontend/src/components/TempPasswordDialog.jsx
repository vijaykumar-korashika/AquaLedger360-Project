import { useState } from "react";
import { Copy } from "lucide-react";
import Modal from "./Modal";

export default function TempPasswordDialog({ title, password, onClose }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
    } catch {
      /* the password can still be selected and copied by hand */
    }
  };
  return (
    <Modal title={title} onClose={onClose} locked>
      <div className="space-y-4">
        <p className="text-sm text-slate-600">
          Give this temporary password to the user in person or over a secure channel. They will be
          asked to choose their own password the first time they sign in.
        </p>
        <div className="flex items-center justify-between rounded-lg border border-slate-300 bg-slate-50 px-4 py-3">
          <code className="select-all text-lg font-semibold tracking-wider">{password}</code>
          <button onClick={copy} className="inline-flex items-center gap-1 text-sm text-sky-600 hover:underline">
            <Copy size={14} /> {copied ? "Copied" : "Copy"}
          </button>
        </div>
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          This is shown only once and cannot be viewed again. If it is lost, reset the password to
          make a new one.
        </p>
        <div className="flex justify-end">
          <button onClick={onClose} className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-700">
            I have saved it
          </button>
        </div>
      </div>
    </Modal>
  );
}