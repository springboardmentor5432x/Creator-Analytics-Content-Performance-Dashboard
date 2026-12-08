import React, { useCallback, useEffect, useState } from "react";
import { apiRequest } from "../api";
import { friendlyError } from "../youtube/useYouTube";
import "./creator.css";

const STATUSES = [
  ["pitched", "Pitched"],
  ["negotiating", "Negotiating"],
  ["active", "Active"],
  ["completed", "Completed"],
  ["declined", "Declined"],
];
const CURRENCIES = ["USD", "INR", "EUR", "GBP"];
const EMPTY = { brand_name: "", contact_email: "", status: "pitched", budget: "", currency: "USD", due_date: "", notes: "" };

function money(amount, currency) {
  if (amount === null || amount === undefined) return "—";
  try {
    return new Intl.NumberFormat("en", { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
  } catch { return `${amount} ${currency}`; }
}

export default function CollaborationView() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("all");
  const [form, setForm] = useState(EMPTY);
  const [editingId, setEditingId] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirmId, setConfirmId] = useState(null);

  const load = useCallback(async () => {
    setError("");
    try { setItems(await apiRequest("/collaborations")); }
    catch (err) { setError(friendlyError(err)); setItems([]); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  function startNew() { setForm(EMPTY); setEditingId(null); setShowForm(true); setError(""); }
  function startEdit(c) {
    setForm({
      brand_name: c.brand_name, contact_email: c.contact_email || "", status: c.status,
      budget: c.budget ?? "", currency: c.currency, due_date: c.due_date || "", notes: c.notes || "",
    });
    setEditingId(c.id); setShowForm(true); setError("");
  }

  async function submit(e) {
    e.preventDefault();
    setSaving(true); setError("");
    const body = {
      brand_name: form.brand_name.trim(),
      contact_email: form.contact_email.trim() || null,
      status: form.status,
      budget: form.budget === "" ? null : Number(form.budget),
      currency: form.currency,
      due_date: form.due_date || null,
      notes: form.notes.trim() || null,
    };
    try {
      if (editingId) await apiRequest(`/collaborations/${editingId}`, { method: "PATCH", body: JSON.stringify(body) });
      else await apiRequest("/collaborations", { method: "POST", body: JSON.stringify(body) });
      setShowForm(false); setEditingId(null); setForm(EMPTY);
      await load();
    } catch (err) { setError(friendlyError(err)); }
    finally { setSaving(false); }
  }

  async function changeStatus(c, status) {
    setError("");
    try { await apiRequest(`/collaborations/${c.id}`, { method: "PATCH", body: JSON.stringify({ status }) }); await load(); }
    catch (err) { setError(friendlyError(err)); }
  }

  async function remove(id) {
    setError("");
    try { await apiRequest(`/collaborations/${id}`, { method: "DELETE" }); setConfirmId(null); await load(); }
    catch (err) { setError(friendlyError(err)); }
  }

  if (items === null) return <div className="yt-loading" role="status"><span className="yt-spinner" /> Loading collaborations…</div>;

  const counts = Object.fromEntries(STATUSES.map(([k]) => [k, items.filter((i) => i.status === k).length]));
  const shown = filter === "all" ? items : items.filter((i) => i.status === filter);
  const pipeline = items.filter((i) => ["pitched", "negotiating", "active"].includes(i.status) && i.budget);
  const pipelineByCur = pipeline.reduce((acc, i) => ({ ...acc, [i.currency]: (acc[i.currency] || 0) + i.budget }), {});

  return (
    <>
      {error && <div className="yt-error" role="alert"><span>{error}</span><span className="yt-error-actions"><button type="button" onClick={load}>Retry</button></span></div>}

      <section className="cx-tiles">
        {STATUSES.map(([k, label]) => (
          <button key={k} type="button" className={`cx-tile ${filter === k ? "active" : ""}`} onClick={() => setFilter(filter === k ? "all" : k)}>
            <strong>{counts[k]}</strong><span>{label}</span>
          </button>
        ))}
      </section>

      <article className="ci-panel yt-panel">
        <div className="ci-panel-heading">
          <div>
            <h3>Collaborations</h3>
            <p>
              Track brand deals from first pitch to completion.
              {Object.keys(pipelineByCur).length > 0 && <> Open pipeline: {Object.entries(pipelineByCur).map(([c, v]) => money(v, c)).join(" + ")}.</>}
            </p>
          </div>
          {!showForm && <button type="button" className="yt-btn primary" onClick={startNew}>+ Add collaboration</button>}
        </div>

        {showForm && (
          <form className="cx-form" onSubmit={submit}>
            <label>Brand / partner *<input value={form.brand_name} onChange={(e) => set("brand_name", e.target.value)} maxLength={120} required autoFocus /></label>
            <label>Contact email<input type="email" value={form.contact_email} onChange={(e) => set("contact_email", e.target.value)} /></label>
            <label>Status
              <select value={form.status} onChange={(e) => set("status", e.target.value)}>
                {STATUSES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </label>
            <label>Budget
              <span className="cx-inline">
                <select value={form.currency} onChange={(e) => set("currency", e.target.value)} aria-label="Currency">
                  {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
                </select>
                <input type="number" min="0" step="1" value={form.budget} onChange={(e) => set("budget", e.target.value)} placeholder="Optional" />
              </span>
            </label>
            <label>Due date<input type="date" value={form.due_date} onChange={(e) => set("due_date", e.target.value)} /></label>
            <label className="cx-wide">Notes<textarea rows={3} maxLength={2000} value={form.notes} onChange={(e) => set("notes", e.target.value)} placeholder="Deliverables, next steps…" /></label>
            <div className="cx-actions cx-wide">
              <button type="submit" className="yt-btn primary" disabled={saving || !form.brand_name.trim()}>{saving ? "Saving…" : editingId ? "Save changes" : "Add collaboration"}</button>
              <button type="button" className="yt-btn" onClick={() => { setShowForm(false); setEditingId(null); }} disabled={saving}>Cancel</button>
            </div>
          </form>
        )}

        <div className="yt-mode-tabs" role="tablist" aria-label="Filter by status">
          {[["all", "All"], ...STATUSES].map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={filter === k} className={filter === k ? "active" : ""} onClick={() => setFilter(k)}>
              {l}{k === "all" ? ` (${items.length})` : ` (${counts[k]})`}
            </button>
          ))}
        </div>

        {shown.length === 0 ? (
          <div className="yt-empty-note">
            {items.length === 0 ? "No collaborations yet. Click “Add collaboration” to track your first brand deal." : "Nothing in this status."}
          </div>
        ) : (
          <ul className="cx-list">
            {shown.map((c) => (
              <li key={c.id} className="cx-item">
                <div className="cx-main">
                  <strong>{c.brand_name}</strong>
                  <small>
                    {c.contact_email && <a href={`mailto:${c.contact_email}`}>{c.contact_email}</a>}
                    {c.contact_email && " · "}Budget {money(c.budget, c.currency)}
                    {c.due_date && <> · Due {new Date(`${c.due_date}T00:00:00`).toLocaleDateString("en", { dateStyle: "medium" })}</>}
                  </small>
                  {c.notes && <p>{c.notes}</p>}
                </div>
                <div className="cx-side">
                  <select value={c.status} onChange={(e) => changeStatus(c, e.target.value)} aria-label={`Status for ${c.brand_name}`} className={`cx-status s-${c.status}`}>
                    {STATUSES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                  </select>
                  {confirmId === c.id ? (
                    <span className="cx-confirm">
                      Delete? <button type="button" className="yt-btn danger" onClick={() => remove(c.id)}>Yes</button>
                      <button type="button" className="yt-btn" onClick={() => setConfirmId(null)}>No</button>
                    </span>
                  ) : (
                    <span className="cx-row-actions">
                      <button type="button" className="yt-btn" onClick={() => startEdit(c)}>Edit</button>
                      <button type="button" className="yt-btn danger-outline" onClick={() => setConfirmId(c.id)}>Delete</button>
                    </span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </article>
    </>
  );
}
