import { useCallback, useEffect, useState } from 'react';
import { Clock3, Hash, Info, Lightbulb, RefreshCw, TrendingUp } from 'lucide-react';

import { api } from '../api.js';

const fmtScore = (value) =>
  value == null ? 'N/A' : `${Number(value).toFixed(1)}%`;

function RecommendationsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');

    try {
      const response = await api.get('/recommendations');
      setData(response.data);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setError(
        Array.isArray(detail)
          ? detail.map((item) => item.msg).join(' ')
          : detail || 'Could not load recommendations. Check the backend and retry.'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const coverage = data?.data_coverage;

  return (
    <section className="m2-page">
      <div className="m2-page-heading">
        <div>
          <div className="m2-eyebrow">RECOMMENDATIONS</div>
          <h1>What to do next</h1>
          <p>
            Suggestions are derived from your own stored analytics — posting
            times, hashtags and audience data. Missing inputs show as
            unavailable instead of invented values.
          </p>
        </div>

        <button className="secondary-button" onClick={load} disabled={loading}>
          <RefreshCw size={15} className={loading ? 'spin' : ''} />
          Refresh
        </button>
      </div>

      {loading && (
        <div className="card m2-empty" role="status">
          <RefreshCw size={15} className="spin" /> Loading recommendations…
        </div>
      )}

      {!loading && error && (
        <div className="card m2-empty" role="alert">{error}</div>
      )}

      {!loading && !error && data && (
        <>
          {coverage && (
            <div className="m2-methodology">
              <Info size={15} />
              <span>
                <strong>Data coverage:</strong> {coverage.connected_accounts}{' '}
                connected account{coverage.connected_accounts === 1 ? '' : 's'},{' '}
                {coverage.posts} post{coverage.posts === 1 ? '' : 's'} and{' '}
                {coverage.audience_days} audience-insight day
                {coverage.audience_days === 1 ? '' : 's'} analysed.
              </span>
            </div>
          )}

          <div className="m2-kpi-grid">
            <BestPostingTimesCard postingTimes={data.posting_times} />
            <TopicsCard topics={data.topics} />
          </div>

          <div className="m2-subheading">
            <div>
              <h2><TrendingUp size={16} /> Growth strategy</h2>
              <p>Deterministic checks against your latest stored metrics.</p>
            </div>
          </div>

          <div className="m2-provider-grid">
            {(data.strategies || []).map((strategy) => (
              <article className="m2-provider-card" key={strategy.title}>
                <div className="m2-provider-top">
                  <span className="m2-platform-logo" aria-hidden="true">
                    <Lightbulb size={20} />
                  </span>
                  <span className={`m2-status ${strategy.priority === 'high' ? 'ready' : strategy.priority === 'medium' ? 'needs-setup' : ''}`}>
                    {strategy.priority} priority
                  </span>
                </div>
                <h2>{strategy.title}</h2>
                <p>{strategy.why}</p>
                <p className="m2-methodology-note"><strong>Suggested action:</strong> {strategy.action}</p>
              </article>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

function BestPostingTimesCard({ postingTimes }) {
  return (
    <article className="m2-kpi m2-rec-card">
      <span className="m2-kpi-title"><Clock3 size={15} /> Best posting times</span>

      {postingTimes?.available ? (
        <>
          <ul className="m2-rec-list">
            {postingTimes.slots.map((slot) => (
              <li key={slot.hour}>
                <strong>{slot.hour}</strong>
                <span>
                  {slot.score != null
                    ? `${fmtScore(slot.score)} avg engagement · ${slot.samples} post${slot.samples === 1 ? '' : 's'}`
                    : `audience activity signal${slot.intensity != null ? ` (${slot.intensity})` : ''}`}
                </span>
              </li>
            ))}
          </ul>
          <p className="m2-kpi-caption">{postingTimes.note}</p>
        </>
      ) : (
        <p className="m2-kpi-caption">N/A — {postingTimes?.note || 'no data yet.'}</p>
      )}
    </article>
  );
}

function TopicsCard({ topics }) {
  return (
    <article className="m2-kpi m2-rec-card">
      <span className="m2-kpi-title"><Hash size={15} /> Topic suggestions</span>

      {topics?.available ? (
        <>
          <ul className="m2-rec-list">
            {topics.topics.map((topic) => (
              <li key={topic.tag}>
                <strong>{topic.tag}</strong>
                <span>
                  {fmtScore(topic.avg_engagement)} avg engagement · {topic.samples}{' '}
                  post{topic.samples === 1 ? '' : 's'}
                </span>
              </li>
            ))}
          </ul>
          <p className="m2-kpi-caption">{topics.note}</p>
        </>
      ) : (
        <p className="m2-kpi-caption">N/A — {topics?.note || 'no data yet.'}</p>
      )}
    </article>
  );
}

export default RecommendationsPage;
