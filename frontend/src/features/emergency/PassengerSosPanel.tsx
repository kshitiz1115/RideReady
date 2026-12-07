import { useRef, useState } from 'react';
import { useActivateEmergency, useEmergencyIncident } from './api';
import type { EmergencyIncident } from './types';

interface Props { bookingId: string }

function IncidentDetails({ incident }: { incident: EmergencyIncident }) {
  const detail = useEmergencyIncident(incident.id);
  const current = detail.data ?? incident;
  return <section className="booking-section" aria-labelledby="sos-incident-heading">
    <p className="card-kicker">IN-APP SAFETY INCIDENT</p>
    <h2 id="sos-incident-heading">Incident {current.incident_reference}</h2>
    <p>Status: <strong>{current.status.replaceAll('_', ' ')}</strong></p>
    <p>{current.description || 'Your incident has been recorded for authorized review.'}</p>
    <p className="booking-field-help">MobilityMate records this in-app incident. It does not contact police, ambulance or other emergency services. If you need immediate help, contact local emergency services.</p>
    {detail.isError && <p role="alert">Incident details could not be refreshed. The activation confirmation above is still available.</p>}
    <button type="button" className="button button-secondary" onClick={() => void detail.refetch()} disabled={detail.isFetching}> {detail.isFetching ? 'Refreshing…' : 'Refresh incident details'}</button>
    {current.status_history.length > 0 && <ol aria-label="Incident status history">{current.status_history.map((event, index) => <li key={`${event.created_at}-${index}`}>{event.status.replaceAll('_', ' ')} · <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time></li>)}</ol>}
  </section>;
}

export function PassengerSosPanel({ bookingId }: Props) {
  const activate = useActivateEmergency();
  const idempotencyStorageKey = `mobilitymate:sos-idempotency:${bookingId}`;
  const idempotencyKey = useRef<string | null>(sessionStorage.getItem(idempotencyStorageKey));
  const [confirming, setConfirming] = useState(false);
  const [description, setDescription] = useState('');
  const [incident, setIncident] = useState<EmergencyIncident | null>(null);
  const [error, setError] = useState('');

  async function submit() {
    if (activate.isPending) return;
    setError('');
    idempotencyKey.current ??= crypto.randomUUID();
    sessionStorage.setItem(idempotencyStorageKey, idempotencyKey.current);
    try {
      const result = await activate.mutateAsync({ rideType: 'booking', rideId: bookingId, description: description.trim(), idempotencyKey: idempotencyKey.current });
      setIncident(result);
      setConfirming(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The SOS request could not be completed. You can safely retry.');
    }
  }

  return <section className="booking-section detail-action-card" aria-labelledby="sos-heading">
    <div><p className="card-kicker">SAFETY</p><h2 id="sos-heading">Need urgent assistance?</h2><p>This action records an in-app safety incident for your active assigned ride.</p></div>
    {!incident && !confirming && <button type="button" className="button button-secondary" onClick={() => setConfirming(true)}>Request emergency assistance</button>}
    {confirming && <div className="sos-confirmation" role="group" aria-labelledby="sos-confirm-title">
      <h3 id="sos-confirm-title">Confirm emergency request</h3>
      <p>This sends an in-app incident to authorized responders and eligible trusted contacts. It does not contact police, ambulance or emergency services.</p>
      <label htmlFor="sos-description">Optional description</label>
      <textarea id="sos-description" maxLength={1000} value={description} onChange={(event) => setDescription(event.target.value)} />
      {error && <p role="alert" className="booking-alert">{error}</p>}
      <div className="detail-action-buttons"><button type="button" className="button button-secondary" disabled={activate.isPending} onClick={() => setConfirming(false)}>Go back</button><button type="button" className="button button-primary" disabled={activate.isPending} onClick={() => void submit()}>{activate.isPending ? 'Sending request…' : 'Confirm SOS request'}</button></div>
    </div>}
    {incident && <IncidentDetails incident={incident} />}
    {!confirming && error && <p role="alert" className="booking-alert">{error} <button type="button" className="text-link" onClick={() => { setConfirming(true); }}>Retry</button></p>}
  </section>;
}
