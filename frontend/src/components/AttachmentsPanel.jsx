/**
 * Attachments on a task or a project: upload, preview, download and delete files.
 *
 * - Upload with the button or by dropping files on the box.
 * - Images and PDFs open in a preview; every file can be downloaded.
 * - Files are fetched with the login token (a plain <a href> or <img src> can't send it),
 *   so previews use temporary blob: URLs that are freed when the preview closes.
 * - The server does the real checks (type from the file's bytes, size, permissions);
 *   the quick checks here only save a pointless upload.
 *
 * Props:
 *   owner     { taskId } or { projectId }
 *   canUpload may this user add files here?
 *   readOnly  the project is archived: list and download only
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { attachmentsApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { formatDateTime } from "../utils/format.js";
import { ErrorBox, Modal } from "./ui.jsx";

const MAX_MB = 10; // keep in step with MAX_UPLOAD_MB on the server
const ALLOWED = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf"];

/** "1.4 MB", "820 KB", "512 B" */
export function formatSize(bytes) {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${bytes} B`;
}

/** Quick check before uploading. Returns an error message, or "" if the file looks fine. */
function checkFile(file) {
  const name = file.name.toLowerCase();
  if (!ALLOWED.some((ext) => name.endsWith(ext))) return `${file.name}: only PNG, JPG, GIF, WebP or PDF files`;
  if (file.size > MAX_MB * 1024 * 1024) return `${file.name}: larger than ${MAX_MB} MB`;
  return "";
}

/** Icon for a file type. */
function fileIcon(contentType) {
  if (contentType === "application/pdf") return "📄";
  if (contentType.startsWith("image/")) return "🖼️";
  return "📎";
}

/** Shows one image or PDF in a dialog, from a temporary blob: URL. */
function PreviewDialog({ attachment, onClose }) {
  const [url, setUrl] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let created = null;
    attachmentsApi
      .previewUrl(attachment)
      .then((blobUrl) => {
        created = blobUrl;
        setUrl(blobUrl);
      })
      .catch((err) => setError(err.message));
    return () => created && URL.revokeObjectURL(created); // free the memory when closed
  }, [attachment]);

  return (
    <Modal title={attachment.original_name} onClose={onClose} wide>
      <ErrorBox message={error} />
      {!url && !error && <p className="muted">Loading preview…</p>}
      {url && attachment.content_type === "application/pdf" && (
        <iframe className="attachment-preview-pdf" src={url} title={attachment.original_name} />
      )}
      {url && attachment.content_type.startsWith("image/") && (
        <img className="attachment-preview-img" src={url} alt={attachment.original_name} />
      )}
      <div className="form-actions">
        <button className="btn" onClick={() => attachmentsApi.download(attachment)}>⬇ Download</button>
      </div>
    </Modal>
  );
}

export default function AttachmentsPanel({ owner, canUpload = false, readOnly = false, onChanged }) {
  const { user, isAdmin } = useAuth();
  const [items, setItems] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [previewing, setPreviewing] = useState(null);
  const [error, setError] = useState("");
  const inputRef = useRef(null);
  const ownerKey = JSON.stringify(owner);

  const load = useCallback(() => {
    attachmentsApi
      .list(JSON.parse(ownerKey))
      .then(setItems)
      .catch((err) => setError(err.message));
  }, [ownerKey]);

  useEffect(load, [load]);

  /** Upload files one after another, so each error names its file. */
  const uploadFiles = async (fileList) => {
    const files = [...fileList];
    if (!files.length) return;
    const problems = files.map(checkFile).filter(Boolean);
    const good = files.filter((f) => !checkFile(f));
    setError(problems.join(" · "));
    setUploading(true);
    for (const file of good) {
      try {
        await attachmentsApi.upload(owner, file);
      } catch (err) {
        problems.push(`${file.name}: ${err.message}`);
        setError(problems.join(" · "));
      }
    }
    setUploading(false);
    if (inputRef.current) inputRef.current.value = ""; // allow choosing the same file again
    load();
    onChanged?.();
  };

  const remove = async (attachment) => {
    if (!window.confirm(`Delete "${attachment.original_name}"?`)) return;
    try {
      await attachmentsApi.remove(attachment.id);
      load();
      onChanged?.();
    } catch (err) {
      setError(err.message);
    }
  };

  const allowUpload = canUpload && !readOnly;
  const canDelete = (a) => !readOnly && (isAdmin || a.uploaded_by?.id === user.id);

  return (
    <div className="attachments">
      {allowUpload && (
        <div
          className={`dropzone ${dragOver ? "dropzone-over" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            uploadFiles(e.dataTransfer.files);
          }}
        >
          <input
            ref={inputRef}
            type="file"
            multiple
            hidden
            accept={ALLOWED.join(",")}
            onChange={(e) => uploadFiles(e.target.files)}
          />
          <button className="btn btn-small" type="button" onClick={() => inputRef.current.click()} disabled={uploading}>
            {uploading ? "Uploading…" : "📎 Add files"}
          </button>
          <span className="muted small">or drop them here · PNG, JPG, GIF, WebP or PDF · up to {MAX_MB} MB</span>
        </div>
      )}

      <ErrorBox message={error} />

      {items === null ? (
        <p className="muted small">Loading files…</p>
      ) : items.length === 0 ? (
        <p className="muted small">No files yet.</p>
      ) : (
        <ul className="attachment-list">
          {items.map((a) => (
            <li key={a.id} className="attachment-row">
              <span className="attachment-icon" aria-hidden>{fileIcon(a.content_type)}</span>
              <div className="attachment-info">
                {a.is_previewable ? (
                  <button className="link-btn" onClick={() => setPreviewing(a)}>{a.original_name}</button>
                ) : (
                  <span>{a.original_name}</span>
                )}
                <div className="muted small">
                  {formatSize(a.size_bytes)} · {a.uploaded_by?.full_name ?? "Someone"} · {formatDateTime(a.created_at)}
                </div>
              </div>
              <div className="row-actions">
                <button className="btn btn-small" onClick={() => attachmentsApi.download(a)} aria-label={`Download ${a.original_name}`}>
                  ⬇
                </button>
                {canDelete(a) && (
                  <button className="btn btn-small btn-danger-ghost" onClick={() => remove(a)} aria-label={`Delete ${a.original_name}`}>
                    ✕
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {previewing && <PreviewDialog attachment={previewing} onClose={() => setPreviewing(null)} />}
    </div>
  );
}
