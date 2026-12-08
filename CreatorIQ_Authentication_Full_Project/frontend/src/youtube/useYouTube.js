import { useCallback, useEffect, useRef, useState } from "react";
import { apiRequest } from "../api";

const BASE = "/social/youtube";

/** Turn thrown errors into a message that tells the user what actually happened. */
export function friendlyError(err) {
  if (err instanceof TypeError) {
    // fetch() rejects with TypeError when the server is unreachable / CORS blocked.
    return "Cannot reach the CreatorIQ server. Check that the backend is running, then retry.";
  }
  return err?.message || "Something went wrong. Please try again.";
}

export const UNAVAILABLE = "Unavailable";

export function formatNumber(value, { compact = true } = {}) {
  if (value === null || value === undefined) return UNAVAILABLE;
  if (compact && Math.abs(value) >= 10000) {
    return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(value);
  }
  return new Intl.NumberFormat("en").format(value);
}

export function formatPercent(value) {
  return value === null || value === undefined ? UNAVAILABLE : `${value.toFixed(2)}%`;
}

export function formatDate(value, opts = { year: "numeric", month: "short", day: "numeric" }) {
  if (!value) return UNAVAILABLE;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? UNAVAILABLE : d.toLocaleDateString("en", opts);
}

export function formatDateTime(value) {
  if (!value) return UNAVAILABLE;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? UNAVAILABLE : d.toLocaleString("en", { dateStyle: "medium", timeStyle: "short" });
}

/** Loads the creator's YouTube connection, analytics and videos from the API. */
export function useYouTube() {
  const [status, setStatus] = useState("loading"); // loading | disconnected | ready | error
  const [channel, setChannel] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [videos, setVideos] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(""); // "" | connect | refresh | disconnect
  const [actionError, setActionError] = useState("");
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true; // StrictMode re-runs effects: must be re-armed on every mount
    return () => { mounted.current = false; };
  }, []);

  const load = useCallback(async () => {
    setLoadError("");
    try {
      const ch = await apiRequest(`${BASE}/channel`);
      if (!mounted.current) return;
      if (!ch.connected) {
        setChannel(null); setAnalytics(null); setVideos([]);
        setStatus("disconnected");
        return;
      }
      const [stats, vids] = await Promise.all([
        apiRequest(`${BASE}/analytics`),
        apiRequest(`${BASE}/videos?page_size=100&sort=published&order=desc`),
      ]);
      if (!mounted.current) return;
      setChannel(stats.channel || ch.channel);
      setAnalytics(stats);
      setVideos(vids.items);
      setStatus("ready");
    } catch (err) {
      if (!mounted.current) return;
      setLoadError(friendlyError(err));
      setStatus("error");
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  /** Returns {candidates} when the user must choose, otherwise {connected:true}. */
  const connect = useCallback(async (body) => {
    setActionError(""); setBusy("connect");
    try {
      const res = await apiRequest(`${BASE}/connect`, { method: "POST", body: JSON.stringify(body) });
      if (res.status === "choose") return { candidates: res.candidates };
      await load(); // fetch real data immediately - no page reload needed
      return { connected: true };
    } catch (err) {
      setActionError(friendlyError(err));
      return { error: true };
    } finally {
      if (mounted.current) setBusy("");
    }
  }, [load]);

  const refresh = useCallback(async () => {
    setActionError(""); setBusy("refresh");
    try {
      await apiRequest(`${BASE}/refresh`, { method: "POST" });
    } catch (err) {
      setActionError(friendlyError(err));
    }
    await load(); // reload even on failure so last_refresh_error is shown
    if (mounted.current) setBusy("");
  }, [load]);

  const disconnect = useCallback(async () => {
    setActionError(""); setBusy("disconnect");
    try {
      await apiRequest(`${BASE}/disconnect`, { method: "DELETE" });
      await load();
    } catch (err) {
      setActionError(friendlyError(err));
    } finally {
      if (mounted.current) setBusy("");
    }
  }, [load]);

  return {
    status, channel, analytics, videos, loadError, busy, actionError,
    setActionError, load, connect, refresh, disconnect,
  };
}
