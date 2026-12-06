import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext';
import { ApiRequestError } from '../lib/api';

type DriverProfile = {
  id: string; legal_name: string | null; address: string | null; licence_number: string;
  date_of_birth: string | null; licence_issuing_country: string; licence_expiry: string; years_experience: number | null;
  emergency_contact_name: string | null; emergency_contact_phone: string | null;
  verification_status: string; background_status: string; review_feedback: string | null;
  is_available: boolean; unavailable_until: string | null;
  availability_schedules?: { weekday: number; start_time: string; end_time: string }[];
};
type Vehicle = { id: string; registration_number: string; registration_region: string; make: string; model: string; model_year: number | null; verification_status: string; review_feedback: string | null; wheelchair_accessible: boolean; capabilities: string[] };
type DocumentRecord = { id: string; document_type: string; status: string; review_reason: string | null; file_size: number };

const statusCopy: Record<string, string> = {
  not_submitted: 'Start your application to begin driver verification.',
  pending: 'Your application is in the review queue. You can add documents while it is pending.',
  under_review: 'Our operations team is reviewing your information and submitted documents.',
  rejected: 'Your application needs changes. Review the feedback below, update your application, and resubmit.',
  verified: 'Your driver profile is approved. You can manage vehicles and availability below.',
  suspended: 'Your driver access is temporarily suspended. Contact MobilityMate support for next steps.',
};

export function DriverPortalPage() {
  const { apiRequest } = useAuth();
  const [profile, setProfile] = useState<DriverProfile | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const reload = useCallback(async () => {
    try {
      const found = await apiRequest<DriverProfile>('drivers/me');
      setProfile(found);
      setProfileLoaded(true);
      const [foundVehicles, foundDocs] = await Promise.all([
        apiRequest<Vehicle[]>('drivers/me/vehicles').catch(() => []),
        apiRequest<DocumentRecord[]>('drivers/me/documents').catch(() => []),
      ]);
      setVehicles(foundVehicles);
      setDocuments(foundDocs);
    } catch (cause) {
      // A 404 means this account has not applied. A server/network error must not
      // present an empty application form as if the user's profile disappeared.
      if (cause instanceof ApiRequestError && cause.statusCode === 404) {
        setProfile(null);
        setProfileLoaded(true);
      } else {
        setError(cause instanceof Error ? cause.message : 'Driver profile could not be loaded.');
      }
    } finally {
      setLoading(false);
    }
  }, [apiRequest]);

  useEffect(() => { void reload(); }, [reload]);

  async function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setMessage('');
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const payload = {
      legal_name: String(form.get('legal_name')), address: String(form.get('address')),
      date_of_birth: String(form.get('date_of_birth')), licence_number: String(form.get('licence_number')),
      licence_issuing_country: String(form.get('licence_issuing_country')).toUpperCase(),
      licence_expiry: String(form.get('licence_expiry')), years_experience: Number(form.get('years_experience')),
      emergency_contact_name: String(form.get('emergency_contact_name')),
      emergency_contact_phone: String(form.get('emergency_contact_phone')),
    };
    try {
      await apiRequest(`drivers/me/application`, { method: profile ? 'PATCH' : 'POST', body: JSON.stringify(payload) });
      setMessage('Application submitted. Driver privileges are granted only after administrator approval.');
      await reload();
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Application could not be submitted.'); }
    finally { setBusy(false); }
  }

  async function addVehicle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setMessage('');
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const capabilities = form.getAll('capabilities').map(String);
    const payload = {
      registration_number: String(form.get('registration_number')), registration_region: String(form.get('registration_region')),
      make: String(form.get('make')), model: String(form.get('model')), model_year: Number(form.get('model_year')) || null,
      colour: String(form.get('colour')) || null, category: String(form.get('category')) || null,
      seating_capacity: Number(form.get('seating_capacity')), wheelchair_accessible: form.get('wheelchair_accessible') === 'on',
      wheelchair_spaces: Number(form.get('wheelchair_spaces') || 0), insurance_expiry: String(form.get('insurance_expiry')) || null,
      registration_details: String(form.get('registration_details')) || null, capabilities,
    };
    try {
      await apiRequest('drivers/me/vehicles', { method: 'POST', body: JSON.stringify(payload) });
      setMessage('Vehicle submitted for administrator verification.'); formElement.reset(); await reload();
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Vehicle could not be submitted.'); }
    finally { setBusy(false); }
  }

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setMessage('');
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const file = form.get('file');
    if (!(file instanceof File) || file.size === 0) { setError('Choose a document to upload.'); setBusy(false); return; }
    const type = String(form.get('document_type'));
    const vehicleId = String(form.get('vehicle_id') || '');
    const query = new URLSearchParams({ document_type: type });
    if (vehicleId) query.set('vehicle_id', vehicleId);
    try {
      await apiRequest(`drivers/me/documents?${query}`, { method: 'POST', headers: { 'Content-Type': file.type }, body: file });
      setMessage('Document securely uploaded for review.'); formElement.reset(); await reload();
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Document could not be uploaded.'); }
    finally { setBusy(false); }
  }

  async function setAvailable(value: boolean, unavailableUntil: string | null = null) {
    if (!profile) return;
    setError('');
    try {
      const updated = await apiRequest<DriverProfile>('drivers/me/availability', { method: 'PATCH', body: JSON.stringify({ is_available: value, unavailable_until: unavailableUntil }) });
      setProfile(updated);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Availability could not be changed.'); }
  }

  async function saveSchedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setMessage(''); setBusy(true);
    const form = new FormData(event.currentTarget);
    const start_time = String(form.get('start_time'));
    const end_time = String(form.get('end_time'));
    const schedule = form.getAll('weekday').map((weekday) => ({ weekday: Number(weekday), start_time, end_time }));
    try {
      await apiRequest('drivers/me/availability/schedule', { method: 'PUT', body: JSON.stringify(schedule) });
      setMessage('Weekly working hours saved.');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Working hours could not be saved.'); }
    finally { setBusy(false); }
  }

  if (loading) return <section className="section-wrap driver-portal" aria-busy="true"><p role="status">Loading driver profile…</p></section>;
  if (!profileLoaded) return <section className="section-wrap driver-portal"><p className="form-error" role="alert">{error || 'Driver profile could not be loaded.'}</p><button type="button" className="button button-primary" onClick={() => { setLoading(true); void reload(); }}>Retry</button></section>;
  const editable = !profile || ['not_submitted', 'rejected'].includes(profile.verification_status);
  return (
    <section className="section-wrap driver-portal" aria-labelledby="driver-title">
      <header className="driver-page-heading"><p className="eyebrow">DRIVER WORKSPACE</p><h1 id="driver-title">Driver profile &amp; vehicles</h1><p>Manage your application, accessibility capabilities, documents, and availability.</p></header>
      {error && <p className="form-error" role="alert">{error}</p>}{message && <p className="driver-success" role="status">{message}</p>}
      {profile && <article className="driver-panel" aria-labelledby="application-status"><div className="driver-panel-title"><h2 id="application-status">Application status</h2><span className="status-pill">{profile.verification_status.replaceAll('_', ' ')}</span></div><p>{statusCopy[profile.verification_status] ?? 'Check back for updates.'}</p>{profile.review_feedback && <p className="driver-feedback"><strong>Administrator feedback:</strong> {profile.review_feedback}</p>}<div className="driver-profile-facts"><p><strong>Legal name:</strong> {profile.legal_name}</p><p><strong>Address:</strong> {profile.address}</p><p><strong>Date of birth:</strong> {profile.date_of_birth}</p><p><strong>Licence:</strong> {profile.licence_number} ({profile.licence_issuing_country}), expires {profile.licence_expiry}</p><p><strong>Driving experience:</strong> {profile.years_experience ?? 0} years</p><p><strong>Emergency contact:</strong> {profile.emergency_contact_name} · {profile.emergency_contact_phone}</p></div></article>}
      {editable && <form className="driver-panel driver-form" onSubmit={apply}>
        <h2>{profile ? 'Update and resubmit application' : 'Apply to become a driver'}</h2>
        <p>Your account remains a passenger account until an administrator approves your application.</p>
        <div className="driver-form-grid">
          <label>Full legal name<input name="legal_name" required defaultValue={profile?.legal_name ?? ''} /></label>
          <label>Home address<input name="address" required defaultValue={profile?.address ?? ''} /></label>
          <label>Date of birth<input name="date_of_birth" type="date" required defaultValue={profile?.date_of_birth ?? ''} /></label>
          <label>Driving licence number<input name="licence_number" required defaultValue={profile?.licence_number ?? ''} /></label>
          <label>Licence issuing country (2-letter code)<input name="licence_issuing_country" minLength={2} maxLength={2} required defaultValue={profile?.licence_issuing_country ?? ''} /></label>
          <label>Licence expiry<input name="licence_expiry" type="date" required defaultValue={profile?.licence_expiry ?? ''} /></label>
          <label>Years of driving experience<input name="years_experience" type="number" min="0" max="70" required defaultValue={profile?.years_experience ?? 0} /></label>
          <label>Emergency contact name<input name="emergency_contact_name" required defaultValue={profile?.emergency_contact_name ?? ''} /></label>
          <label>Emergency contact phone<input name="emergency_contact_phone" type="tel" placeholder="+14155550100" required defaultValue={profile?.emergency_contact_phone ?? ''} /></label>
        </div>
        <button className="button button-primary" disabled={busy}>{busy ? 'Submitting…' : profile ? 'Resubmit application' : 'Submit driver application'}</button>
      </form>}
      {profile && <>
        <article className="driver-panel"><div className="driver-panel-title"><h2>Availability</h2><span className="status-pill">{profile.is_available ? 'Available' : 'Unavailable'}</span></div><p>Availability can be changed after driver approval. Set the regular days and hours when you can accept trips.</p>{profile.unavailable_until && <p>Marked unavailable until {new Date(profile.unavailable_until).toLocaleString()}.</p>}{Boolean(profile.availability_schedules?.length) && <p>Working hours: {profile.availability_schedules?.map((item) => `${['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][item.weekday]} ${item.start_time.slice(0,5)}–${item.end_time.slice(0,5)}`).join(', ')}</p>}<button type="button" className="button button-primary" disabled={profile.verification_status !== 'verified'} onClick={() => void setAvailable(!profile.is_available)}>{profile.is_available ? 'Set unavailable' : 'Set available'}</button>
          {profile.verification_status === 'verified' && <form className="driver-temporary-unavailable" onSubmit={(event) => { event.preventDefault(); const value = new FormData(event.currentTarget).get('unavailable_until'); void setAvailable(false, value ? new Date(String(value)).toISOString() : null); }}><label>Mark unavailable until<input name="unavailable_until" type="datetime-local" required /></label><button type="submit" className="button button-secondary">Save temporary unavailability</button></form>}
          {profile.verification_status === 'verified' && <form className="driver-schedule-form" onSubmit={saveSchedule}><fieldset className="driver-capabilities"><legend>Weekly working days</legend>{['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map((day, index) => <label key={day}><input type="checkbox" name="weekday" value={index} /> {day}</label>)}</fieldset><div className="driver-form-grid"><label>Start time<input name="start_time" type="time" defaultValue="09:00" required /></label><label>End time<input name="end_time" type="time" defaultValue="17:00" required /></label></div><button className="button button-primary" disabled={busy}>Save working hours</button></form>}
        </article>
        <article className="driver-panel"><h2>Verification documents</h2><form className="driver-form-grid" onSubmit={uploadDocument}>
          <label>Document type<select name="document_type"><option value="driving_licence">Driving licence</option><option value="identity">Government identity proof</option><option value="vehicle_registration">Vehicle registration certificate</option><option value="vehicle_insurance">Vehicle insurance</option><option value="pollution_certificate">Pollution certificate</option></select></label>
          <label>Related vehicle (for vehicle documents)<select name="vehicle_id"><option value="">Driver document</option>{vehicles.map((vehicle) => <option key={vehicle.id} value={vehicle.id}>{vehicle.registration_number}</option>)}</select></label>
          <label>PDF, JPEG or PNG (max 10 MB)<input type="file" name="file" accept="application/pdf,image/jpeg,image/png" required /></label>
          <button className="button button-primary" disabled={busy}>Upload document</button>
        </form>
        <ul className="driver-list">{documents.map((doc) => <li key={doc.id}><strong>{doc.document_type.replaceAll('_', ' ')}</strong><span>{doc.status.replaceAll('_', ' ')}</span>{doc.review_reason && <p>{doc.review_reason}</p>}</li>)}</ul></article>
        {profile.verification_status === 'verified' && <form className="driver-panel driver-form" onSubmit={addVehicle}><h2>Register a vehicle</h2><p>New vehicles are unavailable for service until administrator verification.</p><div className="driver-form-grid">
          <label>Registration number<input name="registration_number" required /></label><label>Registration region<input name="registration_region" minLength={2} maxLength={8} required /></label>
          <label>Manufacturer<input name="make" required /></label><label>Model<input name="model" required /></label>
          <label>Manufacturing year<input name="model_year" type="number" min="1950" max={new Date().getFullYear() + 1} /></label><label>Colour<input name="colour" /></label>
          <label>Vehicle category<input name="category" /></label><label>Seating capacity<input name="seating_capacity" type="number" min="1" max="50" defaultValue="4" required /></label>
          <label>Wheelchair spaces<input name="wheelchair_spaces" type="number" min="0" max="20" defaultValue="0" /></label><label>Insurance expiry<input name="insurance_expiry" type="date" /></label>
          <label>Registration details<input name="registration_details" /></label>
        </div><label className="driver-checkbox"><input type="checkbox" name="wheelchair_accessible" /> Wheelchair accessible</label>
        <fieldset className="driver-capabilities"><legend>Accessibility and assistance capabilities</legend>{[['wheelchair_ramp','Wheelchair ramp'],['wheelchair_lift','Wheelchair lift'],['wheelchair_securement','Wheelchair securement'],['step_free_entry','Step-free entry'],['assisted_entry','Assisted entry'],['extra_luggage_space','Extra luggage space'],['transfer_assistance','Transfer assistance']].map(([value,label]) => <label key={value}><input type="checkbox" name="capabilities" value={value} /> {label}</label>)}</fieldset>
        <button className="button button-primary" disabled={busy}>Submit vehicle for review</button></form>}
        <article className="driver-panel"><h2>My vehicles</h2>{vehicles.length ? <ul className="driver-list">{vehicles.map((vehicle) => <li key={vehicle.id}><strong>{vehicle.make} {vehicle.model} · {vehicle.registration_number}</strong><span>{vehicle.verification_status.replaceAll('_', ' ')}</span><p>{vehicle.wheelchair_accessible ? 'Wheelchair accessible' : 'Standard access'}{vehicle.capabilities.length ? ` · ${vehicle.capabilities.map((capability) => capability.replaceAll('_', ' ')).join(', ')}` : ''}</p>{vehicle.review_feedback && <p>{vehicle.review_feedback}</p>}</li>)}</ul> : <p>No vehicles submitted yet.</p>}</article>
      </>}
    </section>
  );
}
