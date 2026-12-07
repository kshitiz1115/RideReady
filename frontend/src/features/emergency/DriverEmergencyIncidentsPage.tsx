import { Link } from 'react-router-dom';
import { useAcknowledgeEmergency, useDriverEmergencyIncidents } from './api';
import { ApiRequestError } from '../../lib/api';

function errorMessage(error: unknown) {
  if (error instanceof ApiRequestError && error.statusCode === 403) return 'This driver account cannot access these incidents.';
  return error instanceof Error ? error.message : 'Emergency incidents could not be loaded. Please try again.';
}

export function DriverEmergencyIncidentsPage() {
  const incidents = useDriverEmergencyIncidents();
  const acknowledge = useAcknowledgeEmergency();
  if (incidents.isLoading) return <main className="section-wrap driver-portal"><p role="status">Loading emergency incidents…</p></main>;
  if (incidents.isError) return <main className="section-wrap driver-portal"><div className="driver-feedback" role="alert"><p>{errorMessage(incidents.error)}</p><button className="button button-secondary" type="button" onClick={() => void incidents.refetch()}>Try again</button></div></main>;
  const items = incidents.data?.items ?? [];
  return <main className="section-wrap driver-portal driver-workspace">
    <Link to="/driver/dashboard" className="text-link">← Driver dashboard</Link>
    <header className="driver-page-heading"><p className="eyebrow">DRIVER PORTAL / SAFETY</p><h1>Ride safety incidents</h1><p>Incidents attached to rides assigned to your driver account.</p></header>
    {acknowledge.isError && <p role="alert" className="driver-feedback">{errorMessage(acknowledge.error)}</p>}
    {!items.length ? <section className="driver-panel driver-empty"><h2>No ride incidents</h2><p>There are no emergency incidents associated with your assigned rides.</p><button type="button" className="button button-secondary" onClick={() => void incidents.refetch()}>Refresh incidents</button></section> : <div className="driver-cards">{items.map((incident) => <article className="driver-portal-card" key={incident.id}>
      <div className="driver-card-heading"><div><p className="card-kicker">SAFETY INCIDENT</p><h2>{incident.incident_reference}</h2></div><span className={`driver-status status-${incident.status}`}>{incident.status.replaceAll('_', ' ')}</span></div>
      <dl className="driver-card-facts"><div><dt>Ride</dt><dd>{incident.ride_type && incident.ride_id ? `${incident.ride_type === 'occurrence' ? 'Recurring occurrence' : 'Booking'} · ${incident.ride_id.slice(0, 8)}` : 'Ride reference unavailable'}</dd></div><div><dt>Reported</dt><dd><time dateTime={incident.occurred_at}>{new Date(incident.occurred_at).toLocaleString()}</time></dd></div><div><dt>Incident type</dt><dd>{incident.incident_type}</dd></div></dl>
      {incident.description && <p>{incident.description}</p>}
      {incident.status === 'active' && <button type="button" className="button button-primary" disabled={acknowledge.isPending} onClick={() => acknowledge.mutate(incident.id)}>{acknowledge.isPending ? 'Acknowledging…' : 'Acknowledge incident'}</button>}
      {incident.status_history.length > 0 && <details><summary>Incident status history</summary><ol>{incident.status_history.map((event, index) => <li key={`${event.created_at}-${index}`}>{event.status.replaceAll('_', ' ')} · <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time></li>)}</ol></details>}
    </article>)}</div>}
    <p className="driver-meta">This interface records in-app incident information only. It does not indicate that emergency services have been contacted.</p>
  </main>;
}
