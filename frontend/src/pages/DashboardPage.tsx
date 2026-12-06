import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';

export function DashboardPage() {
  const { user } = useAuth();
  return (
    <section className="dashboard-page section-wrap" aria-labelledby="dashboard-title">
      <div className="dashboard-heading">
        <div><p className="eyebrow"><span className="eyebrow-dot" /> YOUR MOBILITY SPACE</p><h1 id="dashboard-title">Good to have you here{user ? `, ${user.full_name.split(' ')[0]}` : ''}.</h1><p>Consider this your starting point. Your personal mobility tools will live here as the platform grows.</p></div>
        <div className="date-chip"><span aria-hidden="true">◷</span> Your dashboard</div>
      </div>
      <div className="dashboard-grid">
        <article className="dashboard-card welcome-card"><div className="welcome-orbit" aria-hidden="true">↗</div><p className="card-kicker">A FRESH START</p><h2>Your next journey<br />starts with a plan.</h2><p>MobilityMate is being built to help you make travel decisions that feel right for you.</p><Link className="button button-primary" to="/">Discover MobilityMate <span aria-hidden="true">→</span></Link></article>
        <article className="dashboard-card"><div className="card-icon icon-green" aria-hidden="true">⌖</div><p className="card-kicker">JOURNEY PLANNING</p><h3>Find your way, your way.</h3><p>Accessible journey planning is part of what we're building next.</p><span className="status-pill">Coming soon</span></article>
        <article className="dashboard-card"><div className="card-icon icon-peach" aria-hidden="true">♡</div><p className="card-kicker">YOUR PREFERENCES</p><h3>Make it yours.</h3><p>Your preferences will help shape a more personal mobility experience.</p><span className="status-pill">Coming soon</span></article>
      </div>
      <p className="dashboard-note"><span aria-hidden="true">✳</span> This foundation is ready for the next chapter of MobilityMate.</p>
    </section>
  );
}
