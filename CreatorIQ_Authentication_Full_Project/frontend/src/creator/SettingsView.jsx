import React, { useState } from "react";
import { apiRequest } from "../api";
import { friendlyError } from "../youtube/useYouTube";
import "./creator.css";

export default function SettingsView({ user, onUserUpdate, goTo }) {
  const [form, setForm] = useState({
    full_name: user?.full_name || "",
    bio: user?.bio || "",
    social_links: user?.social_links || "",
  });
  const [notify, setNotify] = useState(user?.email_notifications ?? true);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState({ type: "", text: "" });
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  function applyUser(updated) {
    try { sessionStorage.setItem("user", JSON.stringify(updated)); } catch { /* storage unavailable */ }
    onUserUpdate(updated);
  }

  async function saveProfile(e) {
    e.preventDefault();
    if (form.full_name.trim().length < 2) return setMsg({ type: "error", text: "Please enter your full name (at least 2 characters)." });
    setBusy("profile"); setMsg({ type: "", text: "" });
    try {
      const updated = await apiRequest("/users/profile", {
        method: "PUT",
        body: JSON.stringify({ full_name: form.full_name.trim(), bio: form.bio.trim() || null, social_links: form.social_links.trim() || null }),
      });
      applyUser(updated);
      setMsg({ type: "ok", text: "Profile saved." });
    } catch (err) { setMsg({ type: "error", text: friendlyError(err) }); }
    finally { setBusy(""); }
  }

  async function saveNotifications(value) {
    setNotify(value); setBusy("account"); setMsg({ type: "", text: "" });
    try {
      const updated = await apiRequest("/users/account", {
        method: "PUT",
        body: JSON.stringify({ theme_preference: user?.theme_preference || "system", email_notifications: value }),
      });
      applyUser(updated);
      setMsg({ type: "ok", text: "Notification preference saved." });
    } catch (err) { setNotify(!value); setMsg({ type: "error", text: friendlyError(err) }); }
    finally { setBusy(""); }
  }

  return (
    <>
      {msg.text && (
        <div className={msg.type === "error" ? "yt-error" : "cx-ok"} role={msg.type === "error" ? "alert" : "status"}>
          <span>{msg.text}</span>
        </div>
      )}

      <article className="ci-panel yt-panel">
        <div className="ci-panel-heading"><div><h3>Profile</h3><p>How your name appears across CreatorIQ.</p></div></div>
        <form className="cx-form" onSubmit={saveProfile}>
          <label>Full name<input value={form.full_name} onChange={(e) => set("full_name", e.target.value)} maxLength={120} required /></label>
          <label>Email (cannot be changed here)<input value={user?.email || ""} disabled /></label>
          <label className="cx-wide">Bio<textarea rows={3} maxLength={1000} value={form.bio} onChange={(e) => set("bio", e.target.value)} placeholder="Tell brands about yourself" /></label>
          <label className="cx-wide">Social links<textarea rows={2} maxLength={2000} value={form.social_links} onChange={(e) => set("social_links", e.target.value)} placeholder="One link per line" /></label>
          <div className="cx-actions cx-wide">
            <button type="submit" className="yt-btn primary" disabled={busy === "profile"}>{busy === "profile" ? "Saving…" : "Save profile"}</button>
          </div>
        </form>
      </article>

      <article className="ci-panel yt-panel">
        <div className="ci-panel-heading"><div><h3>Notifications</h3><p>Choose whether CreatorIQ may email you.</p></div></div>
        <label className="cx-switch">
          <input type="checkbox" checked={notify} disabled={busy === "account"} onChange={(e) => saveNotifications(e.target.checked)} />
          <span>Email notifications</span>
        </label>
      </article>

      <article className="ci-panel yt-panel">
        <div className="ci-panel-heading"><div><h3>Connected accounts</h3><p>Connect, refresh or disconnect your YouTube channel.</p></div></div>
        <button type="button" className="yt-btn" onClick={() => goTo("Dashboard")}>Manage YouTube channel →</button>
      </article>

      <article className="ci-panel yt-panel">
        <div className="ci-panel-heading"><div><h3>Account</h3></div></div>
        <table className="yt-table rp-table"><tbody>
          <tr><th>Role</th><td>{user?.role}</td></tr>
          <tr><th>Member since</th><td>{user?.created_at ? new Date(user.created_at).toLocaleDateString("en", { dateStyle: "medium" }) : "—"}</td></tr>
        </tbody></table>
      </article>
    </>
  );
}
