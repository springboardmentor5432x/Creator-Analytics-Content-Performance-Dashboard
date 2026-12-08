import React, { useMemo } from "react";
import { UNAVAILABLE, formatDate, formatDateTime, formatNumber, formatPercent, useYouTube } from "../youtube/useYouTube";
import "./creator.css";

// Prevent spreadsheet formula injection from video titles, then quote for CSV.
function csvCell(value) {
  if (value === null || value === undefined) return "";
  let text = String(value);
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

function download(filename, text) {
  const blob = new Blob(["﻿" + text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}

export default function ReportsView() {
  const yt = useYouTube();
  const { channel, analytics, videos } = yt;
  const generated = useMemo(() => new Date(), [yt.status]); // eslint-disable-line react-hooks/exhaustive-deps

  if (yt.status === "loading") return <div className="yt-loading" role="status"><span className="yt-spinner" /> Preparing report…</div>;
  if (yt.status === "error") {
    return <div className="yt-error" role="alert"><span>{yt.loadError}</span><span className="yt-error-actions"><button type="button" onClick={yt.load}>Retry</button></span></div>;
  }
  if (yt.status === "disconnected") {
    return (
      <section className="ci-panel yt-state">
        <h3>No report yet</h3>
        <p>Connect your YouTube channel from the Dashboard first. Reports are built only from real retrieved data.</p>
      </section>
    );
  }

  const totals = analytics?.video_totals;
  const eng = analytics?.engagement;
  const topViews = [...videos].filter((v) => v.view_count !== null).sort((a, b) => b.view_count - a.view_count).slice(0, 5);
  const topEng = [...videos].filter((v) => v.engagement_rate !== null).sort((a, b) => b.engagement_rate - a.engagement_rate).slice(0, 5);

  function exportVideos() {
    const header = ["Title", "Video URL", "Published", "Views", "Likes", "Comments", "Engagement rate (%)"];
    const rows = videos.map((v) => [v.title, v.url, v.published_at ? v.published_at.slice(0, 10) : "", v.view_count, v.like_count, v.comment_count, v.engagement_rate]);
    const text = [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n");
    download(`creatoriq-${(channel.custom_url || channel.channel_id).replace(/[^\w.-]/g, "")}-videos.csv`, text);
  }

  function exportSnapshots() {
    const header = ["Date", "Subscribers", "Total views", "Videos", "Gained (authorized)", "Lost (authorized)"];
    const rows = (analytics?.snapshots || []).map((s) => [s.date, s.subscriber_count, s.view_count, s.video_count, s.subscribers_gained, s.subscribers_lost]);
    download(`creatoriq-${channel.channel_id}-snapshots.csv`, [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n"));
  }

  return (
    <article className="ci-panel yt-panel report" id="report">
      <div className="ci-panel-heading">
        <div>
          <h3>Channel performance report</h3>
          <p>{channel.title} · generated {formatDateTime(generated)} · data last refreshed {formatDateTime(channel.last_refreshed_at)}</p>
        </div>
        <span className="no-print cx-actions">
          <button type="button" className="yt-btn" onClick={exportVideos} disabled={!videos.length}>⬇ Videos CSV</button>
          <button type="button" className="yt-btn" onClick={exportSnapshots} disabled={!analytics?.snapshots?.length}>⬇ Snapshots CSV</button>
          <button type="button" className="yt-btn primary" onClick={() => window.print()}>🖨 Print / Save as PDF</button>
        </span>
      </div>

      <h4 className="rp-h">Channel summary</h4>
      <table className="yt-table rp-table"><tbody>
        <tr><th>Subscribers</th><td>{channel.subscribers_hidden ? UNAVAILABLE : formatNumber(channel.subscriber_count, { compact: false })}</td></tr>
        <tr><th>Total channel views (all-time)</th><td>{formatNumber(channel.view_count, { compact: false })}</td></tr>
        <tr><th>Published videos (channel)</th><td>{formatNumber(channel.video_count, { compact: false })}</td></tr>
      </tbody></table>

      <h4 className="rp-h">Latest videos ({totals?.videos_counted ?? 0} retrieved)</h4>
      <table className="yt-table rp-table"><tbody>
        <tr><th>Views</th><td>{formatNumber(totals?.views, { compact: false })}</td></tr>
        <tr><th>Likes</th><td>{formatNumber(totals?.likes, { compact: false })} <small>({totals?.likes_videos_with_data ?? 0} videos with likes shown)</small></td></tr>
        <tr><th>Comments</th><td>{formatNumber(totals?.comments, { compact: false })} <small>({totals?.comments_videos_with_data ?? 0} videos with comments on)</small></td></tr>
        <tr><th>Average engagement</th><td>{formatPercent(eng?.average_rate)} <small>({eng?.videos_included ?? 0} of {eng?.videos_total ?? 0} videos; (likes + comments) ÷ views × 100)</small></td></tr>
      </tbody></table>

      <div className="yt-two-col rp-cols">
        <div>
          <h4 className="rp-h">Top 5 by views</h4>
          <ol className="rp-list">{topViews.map((v) => <li key={v.video_id}><span>{v.title}</span><b>{formatNumber(v.view_count, { compact: false })}</b></li>)}</ol>
        </div>
        <div>
          <h4 className="rp-h">Top 5 by engagement</h4>
          {topEng.length ? (
            <ol className="rp-list">{topEng.map((v) => <li key={v.video_id}><span>{v.title}</span><b>{formatPercent(v.engagement_rate)}</b></li>)}</ol>
          ) : <small>Not enough data to calculate engagement.</small>}
        </div>
      </div>

      <h4 className="rp-h">Growth tracking</h4>
      <p className="rp-note">
        {analytics?.snapshots?.length === 0
          ? "No historical subscriber data yet. CreatorIQ begins collecting daily snapshots automatically from today — no manual snapshots needed. Growth charts appear after at least two days of collected data."
          : analytics?.growth?.sufficient_data
          ? `From ${formatDate(analytics.growth.from)} to ${formatDate(analytics.growth.to)}: subscribers ${analytics.growth.subscriber_change === null ? UNAVAILABLE : (analytics.growth.subscriber_change > 0 ? "+" : "") + formatNumber(analytics.growth.subscriber_change, { compact: false })}.`
          : `Tracking started ${analytics?.growth?.tracking_started ? formatDate(analytics.growth.tracking_started) : "today"}. Growth appears after at least two daily snapshots.`}
      </p>

      {analytics?.demographics?.public_audience_insights && (
        <>
          <h4 className="rp-h">Audience & Content Intelligence</h4>
          <p className="rp-note">
            Primary Market: <b>{analytics.demographics.public_audience_insights.channel_country?.name || "Not publicly listed"}</b> ·{" "}
            Content Language: <b>{analytics.demographics.public_audience_insights.content_language?.primary_language || "Untagged"}</b> ·{" "}
            Audience Interaction: <b>{analytics.demographics.public_audience_insights.engagement_indicators?.interaction_level || "Standard Viewership"}</b>
          </p>
        </>
      )}

      <small className="yt-footnote">
        Source: YouTube Data API v3 (public data). Reach, impressions, watch time and private age/gender demographics require channel-owner authorization.
      </small>
    </article>
  );
}
