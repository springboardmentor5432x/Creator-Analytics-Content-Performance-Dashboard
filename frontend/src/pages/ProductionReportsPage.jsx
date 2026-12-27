import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, Bell, CalendarClock, CheckCheck, Download, FileCheck2, FileDown, FileText,
  Pause, Play, Plus, Printer, RefreshCw, Sparkles, X,
} from 'lucide-react';
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { api } from '../api.js';
import { AnimatedNumber, CHART_GRID_PROPS, CHART_TICK_STYLE, ChartTooltipCard } from '../chartTheme.jsx';

const types = [
  { value: 'performance', label: 'Performance report' },
  { value: 'content', label: 'Content analytics report' },
  { value: 'growth', label: 'Growth & trends report' },
  { value: 'audience', label: 'Audience report' },
  { value: 'revenue', label: 'Revenue report' },
];
const formats = [{ value: 'pdf', label: 'PDF' }, { value: 'xlsx', label: 'Excel' }, { value: 'csv', label: 'CSV' }];
const periods = [7, 30, 90];
const platforms = ['', 'YouTube', 'Instagram', 'Facebook', 'LinkedIn', 'X'];

const fmtNum = (val) => new Intl.NumberFormat('en-US', { notation: Number(val || 0) >= 10000 ? 'compact' : 'standard', maximumFractionDigits: 1 }).format(val || 0);
const fmtAxis = (val) => new Intl.NumberFormat('en-US', { notation: Number(val || 0) >= 1000 ? 'compact' : 'standard', maximumFractionDigits: 1 }).format(val || 0);

function selectOption(items, value) { return items.find((item) => item.value === value)?.label || value; }
function periodLabel(days) { return `Last ${days || 30} days`; }
function formatDate(value, options = { month: 'short', day: 'numeric', year: 'numeric' }) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? '—' : parsed.toLocaleDateString('en-US', options);
}

export function NotificationsMenu({ onClose, onUnreadChange }) {
  const [data, setData] = useState({ notifications: [], unread_count: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { const response = await api.get('/notifications'); setData(response.data); onUnreadChange(response.data.unread_count || 0); }
    catch (err) { setError(err?.response?.data?.detail || 'Could not load notifications.'); }
    finally { setLoading(false); }
  }, [onUnreadChange]);
  useEffect(() => { load(); }, [load]);
  const markAll = async () => { try { await api.post('/notifications/read-all'); await load(); } catch (err) { setError(err?.response?.data?.detail || 'Could not update notifications.'); } };
  const markRead = async (notification) => { if (!notification.is_read) { try { await api.post(`/notifications/${notification.id}/read`); await load(); } catch (err) { setError(err?.response?.data?.detail || 'Could not update this notification.'); } } };
  return (
    <section className="notification-menu" aria-label="Notifications">
      <div className="notification-menu-header">
        <div><strong>Notifications</strong><span>{data.unread_count ? `${data.unread_count} unread` : 'All caught up'}</span></div>
        <button className="icon-button" onClick={onClose} aria-label="Close notifications"><X size={16} /></button>
      </div>
      {error && <div className="notification-error" role="alert">{error}</div>}
      {!loading && data.unread_count > 0 && <button className="mark-all-button" onClick={markAll}><CheckCheck size={15} />Mark all as read</button>}
      <div className="notification-list">
        {loading ? <div className="analytics-loading">Loading alerts…</div>
          : data.notifications.length ? data.notifications.map((notification) => (
            <button key={notification.id} onClick={() => markRead(notification)} className={`notification-item ${notification.is_read ? 'read' : ''}`}>
              <i />
              <span><strong>{notification.title}</strong><small>{notification.message}</small><em>{formatDate(notification.created_at, { month: 'short', day: 'numeric' })}</em></span>
            </button>
          )) : <div className="analytics-empty">No notifications yet.</div>}
      </div>
    </section>
  );
}

export default function ProductionReportsPage({ onToast }) {
  const [reports, setReports] = useState([]);
  const [schedules, setSchedules] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [savingSchedule, setSavingSchedule] = useState(false);
  const [downloadingId, setDownloadingId] = useState(null);
  const [scheduleAction, setScheduleAction] = useState(null);
  const [selectedReportId, setSelectedReportId] = useState(null);
  const [previewData, setPreviewData] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(true);
  const [previewError, setPreviewError] = useState('');
  const [error, setError] = useState('');
  const [reportForm, setReportForm] = useState({
    report_type: 'performance',
    format: 'pdf',
    days: 30,
    platform: '',
    range_mode: 'preset',
    start_date: '',
    end_date: '',
  });
  const [scheduleForm, setScheduleForm] = useState({ report_type: 'performance', format: 'pdf', days: 30, cadence: 'weekly' });

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true);
    setError('');
    try {
      const [reportResponse, scheduleResponse] = await Promise.all([api.get('/reports'), api.get('/reports/schedules')]);
      setReports(reportResponse.data.reports || []);
      setSchedules(scheduleResponse.data.schedules || []);
    } catch (err) { setError(err?.response?.data?.detail || 'Could not load reports.'); }
    finally { if (!quiet) setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const loadLivePreview = useCallback(async (formState) => {
    setPreviewLoading(true);
    setPreviewError('');
    try {
      const params = new URLSearchParams({
        report_type: formState.report_type,
        days: String(formState.days || 30),
      });
      if (formState.platform) params.set('platform', formState.platform);
      if (formState.range_mode === 'custom' && formState.start_date && formState.end_date) {
        params.set('start_date', formState.start_date);
        params.set('end_date', formState.end_date);
      }
      const { data } = await api.get(`/reports/preview?${params.toString()}`);
      setPreviewData(data);
    } catch (err) {
      setPreviewError(err?.response?.data?.detail || 'Could not build report preview.');
    } finally {
      setPreviewLoading(false);
    }
  }, []);

  const loadSavedPreview = useCallback(async (reportId) => {
    setPreviewLoading(true);
    setPreviewError('');
    try {
      const { data } = await api.get(`/reports/${reportId}/preview`);
      setPreviewData(data);
    } catch (err) {
      setPreviewError(err?.response?.data?.detail || 'Could not load saved report preview.');
    } finally {
      setPreviewLoading(false);
    }
  }, []);

  useEffect(() => {
    if (reportForm.range_mode === 'custom' && (!reportForm.start_date || !reportForm.end_date)) return;
    loadLivePreview(reportForm);
  }, [reportForm, loadLivePreview]);

  const reportSummary = useMemo(() => {
    const platText = reportForm.platform || 'All platforms';
    const rangeText = reportForm.range_mode === 'custom' && reportForm.start_date && reportForm.end_date
      ? `${reportForm.start_date} to ${reportForm.end_date}`
      : periodLabel(reportForm.days);
    return `${selectOption(types, reportForm.report_type)} · ${platText} · ${rangeText} · ${selectOption(formats, reportForm.format)}`;
  }, [reportForm]);
  const scheduleSummary = useMemo(() => `${selectOption(types, scheduleForm.report_type)} · ${periodLabel(scheduleForm.days)} · ${scheduleForm.cadence}`, [scheduleForm]);
  const updateReport = (field, value) => setReportForm((current) => ({ ...current, [field]: value }));
  const updateSchedule = (field, value) => setScheduleForm((current) => ({ ...current, [field]: value }));

  const createReport = async (event) => {
    if (event) event.preventDefault();
    if (reportForm.range_mode === 'custom' && (!reportForm.start_date || !reportForm.end_date)) {
      setError('Select both start and end dates for a custom reporting range.');
      return;
    }
    setCreating(true);
    setError('');
    try {
      const payload = {
        report_type: reportForm.report_type,
        format: reportForm.format,
        days: reportForm.days,
        platform: reportForm.platform || null,
        start_date: reportForm.range_mode === 'custom' ? reportForm.start_date : null,
        end_date: reportForm.range_mode === 'custom' ? reportForm.end_date : null,
      };
      const { data } = await api.post('/reports/generate', payload);
      setReports((current) => [data, ...current]);
      setSelectedReportId(data.id);
      await loadSavedPreview(data.id);
      onToast(`${data.format.toUpperCase()} report generated and ready to download.`);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setError(Array.isArray(detail) ? detail.map((d) => d.msg).join(' ') : (detail || 'Could not create report.'));
    } finally {
      setCreating(false);
    }
  };

  const download = async (report) => {
    if (!report?.download_url) { setError('This report is not available for download yet.'); return; }
    setDownloadingId(report.id); setError('');
    try {
      const response = await api.get(report.download_url, { responseType: 'blob' });
      const url = window.URL.createObjectURL(response.data);
      const anchor = document.createElement('a');
      anchor.href = url;
      const disposition = response.headers['content-disposition'] || '';
      anchor.download = disposition.match(/filename="?([^";]+)"?/)?.[1] || `creatoriq-report.${report.format}`;
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      window.URL.revokeObjectURL(url);
      onToast('Report download started.');
    } catch (err) { setError(err?.response?.data?.detail || 'Could not download report.'); }
    finally { setDownloadingId(null); }
  };

  const createSchedule = async (event) => {
    event.preventDefault(); setSavingSchedule(true); setError('');
    try {
      const { data } = await api.post('/reports/schedules', scheduleForm);
      setSchedules((current) => [data, ...current]);
      onToast('Report schedule saved.');
    } catch (err) { setError(err?.response?.data?.detail || 'Could not save report schedule.'); }
    finally { setSavingSchedule(false); }
  };

  const toggleSchedule = async (schedule) => {
    setScheduleAction(`toggle-${schedule.id}`); setError('');
    try {
      const { data } = await api.patch(`/reports/schedules/${schedule.id}`, { is_active: !schedule.is_active });
      setSchedules((current) => current.map((item) => item.id === schedule.id ? data : item));
      onToast(data.is_active ? 'Report schedule resumed.' : 'Report schedule paused.');
    } catch (err) { setError(err?.response?.data?.detail || 'Could not update report schedule.'); }
    finally { setScheduleAction(null); }
  };

  const runSchedule = async (schedule) => {
    setScheduleAction(`run-${schedule.id}`); setError('');
    try {
      const { data } = await api.post(`/reports/schedules/${schedule.id}/run`);
      setReports((current) => [data, ...current]);
      setSelectedReportId(data.id);
      await load({ quiet: true });
      await loadSavedPreview(data.id);
      onToast('Scheduled report ready to download.');
    } catch (err) { setError(err?.response?.data?.detail || 'Could not run report schedule.'); }
    finally { setScheduleAction(null); }
  };

  const selectedReport = reports.find((report) => report.id === selectedReportId) || reports[0] || null;
  const validTrendPoints = (previewData?.daily_series || []).filter((d) => d.views !== null && d.views !== undefined);

  return (
    <section className="m3-page reports-page">
      <div className="m3-heading">
        <div>
          <div className="m2-eyebrow">REPORTING STUDIO</div>
          <h1>Reports &amp; Executive Exports</h1>
          <p>Design multi-page A4 PDF performance reports with charts, period comparisons, and scheduled delivery.</p>
        </div>
        <button className="secondary-button" onClick={() => { load(); loadLivePreview(reportForm); }} disabled={loading}>
          <RefreshCw size={15} className={loading ? 'spin' : ''} />Refresh
        </button>
      </div>

      {error && <div className="admin-error" role="alert"><X size={15} /><span>{error}</span><button type="button" className="error-dismiss" onClick={() => setError('')} aria-label="Dismiss">×</button></div>}

      <div className="reports-layout">
        <section className="card report-builder">
          <div className="card-header">
            <div>
              <h3><FileDown size={17} />Create a report</h3>
              <p>Select platform scope, date range, and export format.</p>
            </div>
          </div>
          <form className="report-form" onSubmit={createReport} aria-busy={creating}>
            <label>Report type
              <select value={reportForm.report_type} onChange={(event) => updateReport('report_type', event.target.value)}>
                {types.map((type) => <option value={type.value} key={type.value}>{type.label}</option>)}
              </select>
            </label>
            <label>Platform scope
              <select value={reportForm.platform} onChange={(event) => updateReport('platform', event.target.value)}>
                {platforms.map((p) => <option value={p} key={p || 'all'}>{p || 'All connected platforms'}</option>)}
              </select>
            </label>
            <label>File format
              <select value={reportForm.format} onChange={(event) => updateReport('format', event.target.value)}>
                {formats.map((format) => <option value={format.value} key={format.value}>{format.label}</option>)}
              </select>
            </label>
            <label>Time range
              <select
                value={reportForm.range_mode === 'custom' ? 'custom' : String(reportForm.days)}
                onChange={(event) => {
                  const val = event.target.value;
                  if (val === 'custom') updateReport('range_mode', 'custom');
                  else setReportForm((cur) => ({ ...cur, range_mode: 'preset', days: Number(val) }));
                }}
              >
                {periods.map((days) => <option value={String(days)} key={days}>{periodLabel(days)}</option>)}
                <option value="custom">Custom date range</option>
              </select>
            </label>
            {reportForm.range_mode === 'custom' && (
              <>
                <label>Start date<input type="date" value={reportForm.start_date} onChange={(e) => updateReport('start_date', e.target.value)} required /></label>
                <label>End date<input type="date" value={reportForm.end_date} onChange={(e) => updateReport('end_date', e.target.value)} required /></label>
              </>
            )}
            <div className="report-selection" aria-live="polite"><FileCheck2 size={15} /><span>{reportSummary}</span></div>
            <button className="primary-button report-submit" disabled={creating}>
              {creating ? 'Preparing report…' : 'Create report'}<FileDown size={16} />
            </button>
          </form>
        </section>

        <section className="card report-schedule-builder">
          <div className="card-header">
            <div>
              <h3><CalendarClock size={17} />Schedule a report</h3>
              <p>Automate weekly or monthly executive snapshots.</p>
            </div>
          </div>
          <form className="report-form schedule-form" onSubmit={createSchedule} aria-busy={savingSchedule}>
            <label>Report type
              <select value={scheduleForm.report_type} onChange={(event) => updateSchedule('report_type', event.target.value)}>
                {types.map((type) => <option value={type.value} key={type.value}>{type.label}</option>)}
              </select>
            </label>
            <label>File format
              <select value={scheduleForm.format} onChange={(event) => updateSchedule('format', event.target.value)}>
                {formats.map((format) => <option value={format.value} key={format.value}>{format.label}</option>)}
              </select>
            </label>
            <label>Time range
              <select value={scheduleForm.days} onChange={(event) => updateSchedule('days', Number(event.target.value))}>
                {periods.map((days) => <option value={days} key={days}>{periodLabel(days)}</option>)}
              </select>
            </label>
            <label>Frequency
              <select value={scheduleForm.cadence} onChange={(event) => updateSchedule('cadence', event.target.value)}>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
            <div className="report-selection"><CalendarClock size={15} /><span>{scheduleSummary}</span></div>
            <button className="secondary-button schedule-submit" type="submit" disabled={savingSchedule}>
              {savingSchedule ? 'Saving schedule…' : 'Save schedule'}<Plus size={16} />
            </button>
          </form>
        </section>
      </div>

      {/* Executive Report Document Preview */}
      <section className="card report-document-preview" aria-label="Report preview">
        <div className="report-preview-toolbar">
          <div className="report-brand-lockup">
            <span className="brand-mark"><Activity size={17} strokeWidth={2.6} /></span>
            <span className="brand">creator<span className="brand-iq">IQ</span></span>
            <span className="format-pill">{previewData?.meta?.report_code || 'PREVIEW'}</span>
          </div>
          <div className="report-preview-actions">
            <button type="button" className="secondary-button m2-small-button" onClick={() => createReport()} disabled={creating}>
              <RefreshCw size={14} className={creating ? 'spin' : ''} /> Regenerate
            </button>
            <button type="button" className="secondary-button m2-small-button" onClick={() => window.print()}>
              <Printer size={14} /> Print
            </button>
            {selectedReport && (
              <button
                type="button"
                className="primary-button m2-small-button"
                onClick={() => download(selectedReport)}
                disabled={!selectedReport.download_url || downloadingId === selectedReport.id}
              >
                <Download size={14} /> {downloadingId === selectedReport.id ? 'Preparing…' : `Download ${selectedReport.format.toUpperCase()}`}
              </button>
            )}
          </div>
        </div>

        {previewError && (
          <div className="load-error" role="alert">
            <span>{previewError}</span>
            <button type="button" onClick={() => loadLivePreview(reportForm)}>Retry</button>
          </div>
        )}

        {previewLoading ? (
          <div className="analytics-loading">Building live executive preview…</div>
        ) : previewData ? (
          <div className="report-sheet">
            <header className="report-sheet-header">
              <div>
                <div className="m2-eyebrow">{previewData.meta?.data_source === 'demo' ? 'SAMPLE WORKSPACE SNAPSHOT' : 'PROVIDER-REPORTED ANALYTICS'}</div>
                <h2>{previewData.meta?.title || 'Creator Performance Report'}</h2>
                <p>
                  <strong>Account:</strong> {previewData.meta?.account_name} · <strong>Platforms:</strong> {previewData.meta?.platform_label}
                </p>
                <p>
                  <strong>Period:</strong> {previewData.meta?.period_label} · <strong>Generated:</strong> {previewData.meta?.generated_at}
                </p>
              </div>
            </header>

            <div className="report-kpi-grid">
              {(previewData.kpis || []).map((kpi) => (
                <article className="report-kpi-card" key={kpi.key}>
                  <span>{kpi.label}</span>
                  <strong>
                    {typeof kpi.value === 'number'
                      ? <AnimatedNumber value={kpi.value} formatter={(v) => kpi.key === 'engagement_rate' ? `${Number(v).toFixed(2)}%` : fmtNum(v)} />
                      : kpi.display_value}
                  </strong>
                  <small>{kpi.note}</small>
                </article>
              ))}
            </div>

            <div className="report-charts-grid">
              <div className="report-chart-box report-chart-wide">
                <h4>Views Performance Trend</h4>
                {validTrendPoints.length >= 2 ? (
                  <div className="chart-wipe" style={{ height: 210 }} key={`rpt-trend-${previewData.meta?.start_date}-${previewData.meta?.end_date}`}>
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <AreaChart data={previewData.daily_series} margin={{ top: 10, right: 12, left: 4, bottom: 0 }}>
                        <defs>
                          <linearGradient id="rptViewsGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor="#6D28D9" stopOpacity={0.22} />
                            <stop offset="100%" stopColor="#6D28D9" stopOpacity={0.02} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid {...CHART_GRID_PROPS} />
                        <XAxis dataKey="label" axisLine={false} tickLine={false} minTickGap={24} tick={CHART_TICK_STYLE} />
                        <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={46} />
                        <Tooltip content={<ChartTooltipCard formatter={(v) => [fmtNum(v), 'Views']} />} />
                        <Area type="monotone" dataKey="views" stroke="#6D28D9" strokeWidth={2.4} fill="url(#rptViewsGrad)" connectNulls={false} isAnimationActive={false} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <div className="m2-empty m2-empty-small m2-growth-empty">
                    Historical daily time-series is unavailable for this reporting window ({validTrendPoints.length} synced {validTrendPoints.length === 1 ? 'date' : 'dates'}).
                  </div>
                )}
              </div>

              {(previewData.engagement_breakdown || []).some((e) => e.value > 0) && (
                <div className="report-chart-box">
                  <h4>Engagement Breakdown</h4>
                  <div className="chart-wipe" style={{ height: 190 }}>
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <BarChart data={previewData.engagement_breakdown} margin={{ top: 10, right: 10, left: 4, bottom: 0 }}>
                        <CartesianGrid {...CHART_GRID_PROPS} />
                        <XAxis dataKey="label" axisLine={false} tickLine={false} tick={CHART_TICK_STYLE} />
                        <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={42} />
                        <Tooltip content={<ChartTooltipCard formatter={(v) => [fmtNum(v), 'Count']} />} />
                        <Bar dataKey="value" name="Interactions" fill="#0F766E" radius={[6, 6, 0, 0]} maxBarSize={40} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}

              {(previewData.platform_comparison || []).some((p) => p.views > 0) && (
                <div className="report-chart-box">
                  <h4>Platform Comparison</h4>
                  <div className="chart-wipe" style={{ height: 190 }}>
                    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                      <BarChart data={previewData.platform_comparison} margin={{ top: 10, right: 10, left: 4, bottom: 0 }}>
                        <CartesianGrid {...CHART_GRID_PROPS} />
                        <XAxis dataKey="platform" axisLine={false} tickLine={false} tick={CHART_TICK_STYLE} />
                        <YAxis axisLine={false} tickLine={false} tickFormatter={fmtAxis} tick={CHART_TICK_STYLE} width={42} />
                        <Tooltip content={<ChartTooltipCard formatter={(v) => [fmtNum(v), 'Views']} />} />
                        <Bar dataKey="views" name="Views" fill="#2563EB" radius={[6, 6, 0, 0]} maxBarSize={40} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </div>

            <div className="m2-table-wrap">
              <table className="content-table">
                <thead>
                  <tr>
                    <th>METRIC</th>
                    <th>ACTUAL VALUE</th>
                    <th>PREVIOUS PERIOD</th>
                    <th>% CHANGE</th>
                    <th>REPORTING PERIOD</th>
                  </tr>
                </thead>
                <tbody>
                  {(previewData.comparison_rows || []).map((row) => (
                    <tr key={row.metric}>
                      <td><strong>{row.metric}</strong></td>
                      <td className="table-views">{row.display_value}</td>
                      <td>{row.previous_display}</td>
                      <td><span className="engagement-badge">{row.change_display}</span></td>
                      <td>{row.period_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {(previewData.insights || []).length > 0 && (
              <div className="report-insights-box">
                <h4><Sparkles size={15} /> Performance Insights</h4>
                <ul>
                  {previewData.insights.map((ins, i) => (
                    <li key={i}><strong>{ins.title}:</strong> {ins.detail}</li>
                  ))}
                </ul>
              </div>
            )}

            <footer className="report-sheet-footer">
              <span>{previewData.meta?.disclaimer}</span>
              <span>CreatorIQ PDF Export Ready</span>
            </footer>
          </div>
        ) : null}
      </section>

      <section className="card reports-table">
        <div className="card-header">
          <div>
            <h3><FileText size={17} />Generated reports</h3>
            <p>Click any snapshot to preview it above or download its A4 PDF / Excel / CSV export.</p>
          </div>
          <span className="account-count">{reports.length}</span>
        </div>
        {loading ? <div className="analytics-loading">Loading reports…</div>
          : reports.length ? (
            <div className="report-list">
              {reports.map((report) => (
                <article
                  className={`report-row ${selectedReportId === report.id ? 'is-selected' : ''}`}
                  key={report.id}
                  onClick={() => { setSelectedReportId(report.id); loadSavedPreview(report.id); }}
                  style={{ cursor: 'pointer' }}
                >
                  <div className="report-row-title">
                    <span className="report-file-icon"><FileText size={17} /></span>
                    <div>
                      <strong>{report.title}</strong>
                      <small>{selectOption(types, report.report_type)} · {periodLabel(report.days)}</small>
                    </div>
                  </div>
                  <span className="format-pill">{report.format.toUpperCase()}</span>
                  <time dateTime={report.created_at}>{formatDate(report.created_at)}</time>
                  <span className={`report-ready ${report.status === 'sample' ? 'report-sample' : ''}`}>{report.status}</span>
                  <button className="report-download-button" onClick={(event) => { event.stopPropagation(); download(report); }} disabled={!report.download_url || downloadingId === report.id} aria-label={`Download ${report.title}`}>
                    {downloadingId === report.id ? 'Preparing…' : 'Download'}<Download size={15} />
                  </button>
                </article>
              ))}
            </div>
          ) : <div className="analytics-empty report-empty">No reports yet. Create an export when you are ready.</div>}
      </section>

      <section className="card schedules-list">
        <div className="card-header">
          <div>
            <h3><CalendarClock size={17} />Scheduled reports</h3>
            <p>Review delivery timing and run a report whenever you need one.</p>
          </div>
          <span className="account-count">{schedules.length}</span>
        </div>
        {loading ? <div className="analytics-loading">Loading schedules…</div>
          : schedules.length ? (
            <div className="schedule-items">
              {schedules.map((schedule) => (
                <article className={`schedule-item ${schedule.is_active ? '' : 'is-paused'}`} key={schedule.id}>
                  <div className="schedule-main">
                    <strong>{selectOption(types, schedule.report_type)} <span>· {schedule.format.toUpperCase()}</span></strong>
                    <small>{periodLabel(schedule.days)} · {schedule.cadence} · next run {formatDate(`${schedule.next_run_on}T00:00:00`)}</small>
                  </div>
                  <span className={`schedule-state ${schedule.is_active ? 'is-active' : ''}`}>{schedule.is_active ? 'Active' : 'Paused'}</span>
                  <div className="schedule-actions">
                    <button className="table-icon-button" onClick={() => runSchedule(schedule)} disabled={scheduleAction === `run-${schedule.id}`} aria-label={`Run ${schedule.report_type} schedule now`} title="Run now">
                      {scheduleAction === `run-${schedule.id}` ? <RefreshCw size={14} className="spin" /> : <Play size={14} />}
                    </button>
                    <button className="table-icon-button" onClick={() => toggleSchedule(schedule)} disabled={scheduleAction === `toggle-${schedule.id}`} aria-label={schedule.is_active ? 'Pause schedule' : 'Resume schedule'} title={schedule.is_active ? 'Pause schedule' : 'Resume schedule'}>
                      {scheduleAction === `toggle-${schedule.id}` ? <RefreshCw size={14} className="spin" /> : schedule.is_active ? <Pause size={14} /> : <Play size={14} />}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : <div className="analytics-empty report-empty">No report schedules yet.</div>}
      </section>
    </section>
  );
}