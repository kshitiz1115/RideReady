import { Link } from 'react-router-dom';

export function RoleEntryPage() {
  return (
    <section className="role-entry-page section-wrap" aria-labelledby="role-entry-title">
      <div className="role-entry-heading">
        <p className="eyebrow">WELCOME TO RIDEREADY</p>
        <h1 id="role-entry-title">How would you like to use RideReady?</h1>
        <p>Choose the experience that matches your account role.</p>
      </div>
      <div className="role-entry-grid">
        <article className="role-entry-card">
          <span className="role-entry-icon" aria-hidden="true">P</span>
          <h2>Passenger</h2>
          <p>Book rides, manage journeys and keep your accessibility preferences in one place.</p>
          <div className="role-entry-actions">
            <Link className="button button-primary" to="/passenger/login">Passenger sign in</Link>
            <Link className="text-link" to="/passenger/register">Create passenger account</Link>
          </div>
        </article>
        <article className="role-entry-card">
          <span className="role-entry-icon" aria-hidden="true">D</span>
          <h2>Driver</h2>
          <p>Apply, submit verification documents and manage approved ride availability.</p>
          <div className="role-entry-actions">
            <Link className="button button-secondary" to="/driver/login">Driver sign in</Link>
            <Link className="text-link" to="/driver/register">Start driver application</Link>
          </div>
        </article>
      </div>
      <p className="role-entry-admin">Administrator access is assigned only through administrator approval. <Link to="/login">Use the existing sign-in</Link>.</p>
    </section>
  );
}
