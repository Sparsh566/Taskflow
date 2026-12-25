import React, { useState } from 'react';
import { X, Send, Plus, Trash2, FileText, Upload, AlertCircle } from 'lucide-react';
import { api } from '../services/api';

const ACCEPTED_EXTENSIONS = '.pdf,.docx,.xlsx,.csv,.png,.jpg,.jpeg,.webp';

export default function SubmitEvidenceModal({ task, onClose, onSubmitted }) {
  const [submissionNotes, setSubmissionNotes] = useState('');
  const [documents, setDocuments] = useState([]);
  const [criteria, setCriteria] = useState(
    task.acceptance_criteria?.map((c) => ({ ...c })) || []
  );
  const [newDocTitle, setNewDocTitle] = useState('');
  const [newDocUrl, setNewDocUrl] = useState('');
  const [newDocType, setNewDocType] = useState('link');
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const toggleCriterion = (idx) => {
    const updated = [...criteria];
    updated[idx].completed = !updated[idx].completed;
    setCriteria(updated);
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const uploaded = await api.uploadEvidenceFile(task.id, file, file.name);
      setDocuments((prev) => [
        ...prev,
        {
          id: uploaded.id,
          title: uploaded.title,
          file_type: uploaded.file_type,
          file_url: uploaded.file_url,
          file_size_bytes: uploaded.file_size_bytes,
          sha256_hash: uploaded.sha256_hash,
          uploaded: true,
        },
      ]);
    } catch (err) {
      setError(`File upload failed: ${err.message}`);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const addDocument = () => {
    setError(null);
    const trimmedTitle = newDocTitle.trim();
    const trimmedUrl = newDocUrl.trim();
    if (!trimmedTitle || !trimmedUrl) return;
    if (!/^https?:\/\//i.test(trimmedUrl)) {
      setError('External evidence links must start with http:// or https://');
      return;
    }
    setDocuments((prev) => [
      ...prev,
      { title: trimmedTitle, file_url: trimmedUrl, file_type: newDocType },
    ]);
    setNewDocTitle('');
    setNewDocUrl('');
  };

  const removeDoc = (idx) => {
    setDocuments((prev) => prev.filter((_, i) => i !== idx));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      setLoading(true);
      await api.submitEvidence(task.id, {
        submission_notes: submissionNotes,
        documents: documents.map(({ title, file_type, file_url, file_size_bytes }) => ({
          title,
          file_type,
          file_url,
          file_size_bytes: file_size_bytes ?? null,
        })),
        criteria_updates: criteria,
      });
      onSubmitted();
      onClose();
    } catch (err) {
      setError(`Submission failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm">
      <div className="relative w-full max-w-xl max-h-[90vh] overflow-y-auto rounded-2xl bg-white border border-[#e8e4da] shadow-2xl p-6 sm:p-8 text-slate-800">
        <div className="flex items-center justify-between pb-4 border-b border-slate-100 mb-5">
          <div>
            <h2 className="text-2xl font-black text-slate-900 font-['Outfit']">
              Submit Work for Verification
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">Task: {task.title}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-full bg-slate-100 hover:bg-slate-200 text-slate-500"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">
              Submission Summary & Notes
            </label>
            <textarea
              rows={3}
              required
              placeholder="Describe deliverables and how acceptance criteria were satisfied..."
              value={submissionNotes}
              onChange={(e) => setSubmissionNotes(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-900 focus:outline-none focus:border-slate-800"
            />
          </div>

          {criteria.length > 0 && (
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-2">
                Acceptance Criteria Completion Claims
              </label>
              <div className="space-y-2">
                {criteria.map((item, idx) => (
                  <div
                    key={item.id}
                    onClick={() => toggleCriterion(idx)}
                    className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer hover:border-slate-300 text-xs"
                  >
                    <input
                      type="checkbox"
                      checked={item.completed}
                      onChange={() => {}}
                      className="w-4 h-4 rounded text-slate-900 focus:ring-0 cursor-pointer"
                    />
                    <span className={item.completed ? 'text-slate-900 font-semibold' : 'text-slate-500'}>
                      {item.text}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">
              Upload Deliverable File (Private Storage)
            </label>
            <label className="flex items-center justify-center gap-2 p-4 rounded-xl border-2 border-dashed border-slate-300 hover:border-slate-500 bg-slate-50 cursor-pointer text-xs font-semibold text-slate-700 transition-colors">
              <Upload className="w-4 h-4" />
              <span>{uploading ? 'Uploading to private bucket...' : 'Choose file (PDF, DOCX, XLSX, CSV, PNG, JPG, WEBP)'}</span>
              <input
                type="file"
                accept={ACCEPTED_EXTENSIONS}
                disabled={uploading}
                onChange={handleFileUpload}
                className="hidden"
              />
            </label>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-2">
              Attached Evidence & Approved External Links
            </label>

            {documents.length === 0 ? (
              <p className="text-[11px] text-slate-400 mb-3">
                No files or links attached yet. Upload a file above or add a verified external link below.
              </p>
            ) : (
              <div className="space-y-2 mb-3">
                {documents.map((doc, idx) => (
                  <div
                    key={`${doc.title}-${idx}`}
                    className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs"
                  >
                    <div className="flex items-center gap-2 overflow-hidden">
                      <FileText className="w-4 h-4 text-slate-500 shrink-0" />
                      <div className="truncate">
                        <div className="font-semibold text-slate-800 truncate">{doc.title}</div>
                        <div className="text-[10px] text-slate-500 truncate">
                          {doc.uploaded ? `Stored privately • SHA-256: ${doc.sha256_hash?.slice(0, 12)}...` : doc.file_url}
                        </div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => removeDoc(idx)}
                      className="p-1 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                placeholder="Link title (e.g. GitHub PR)"
                value={newDocTitle}
                onChange={(e) => setNewDocTitle(e.target.value)}
                className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
              />
              <input
                type="url"
                placeholder="https://github.com/..."
                value={newDocUrl}
                onChange={(e) => setNewDocUrl(e.target.value)}
                className="px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
              />
              <div className="flex gap-2">
                <select
                  value={newDocType}
                  onChange={(e) => setNewDocType(e.target.value)}
                  className="px-2 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none"
                >
                  <option value="link">Link</option>
                  <option value="github_pr">GitHub PR</option>
                  <option value="pdf">PDF</option>
                </select>
                <button
                  type="button"
                  onClick={addDocument}
                  className="px-3 py-2 rounded-xl bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add
                </button>
              </div>
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-4 border-t border-slate-100">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-100"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading || uploading}
              className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-[#141518] text-white text-xs font-bold hover:bg-slate-800 disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              {loading ? 'Submitting...' : 'Submit for Review'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
