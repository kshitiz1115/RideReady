import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../auth/AuthContext';
import { ApiRequestError } from '../../lib/api';
import { useCreateBooking } from './api';
import { errorMessage } from './components';
import type { Booking, BookingWrite } from './types';

export const accessibilityOptions = [
  ['wheelchair', 'Wheelchair user'], ['powered_wheelchair', 'Powered wheelchair'],
  ['walker', 'Walker'], ['cane_or_crutches', 'Cane or crutches'],
  ['transfer_assistance', 'Transfer assistance'], ['visual_assistance', 'Visual assistance'],
  ['hearing_assistance', 'Hearing assistance'], ['service_animal', 'Travelling with a service animal'],
  ['extra_time', 'Extra time for boarding'], ['other', 'Other accessibility need'],
] as const;

function localDateTimeMin(): string {
  const date = new Date(Date.now() + 5 * 60_000);
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  return date.toISOString().slice(0, 16);
}

export function LocationFields({ prefix, title, errors = {} }: { prefix: 'pickup' | 'dropoff'; title: string; errors?: Record<string, string> }) {
  const latitudeErrorId = `${prefix}-latitude-error`;
  const longitudeErrorId = `${prefix}-longitude-error`;
  const helpId = `${prefix}-coordinates-help`;
  return <fieldset className="booking-fieldset">
    <legend>{title}</legend>
    <label className="booking-field">Location name<input name={`${prefix}_label`} required maxLength={240} aria-invalid={Boolean(errors[`${prefix}_label`])} placeholder={prefix === 'pickup' ? 'e.g. Home, 24 Oak Street' : 'e.g. City Medical Centre'} />{errors[`${prefix}_label`] && <span className="field-error">{errors[`${prefix}_label`]}</span>}</label>
    <div className="booking-coordinate-grid">
      <label className="booking-field">Latitude<input name={`${prefix}_latitude`} type="number" required min={-90} max={90} step="any" inputMode="decimal" aria-invalid={Boolean(errors[`${prefix}_latitude`])} aria-describedby={`${helpId}${errors[`${prefix}_latitude`] ? ` ${latitudeErrorId}` : ''}`} placeholder="37.7749" />{errors[`${prefix}_latitude`] && <span className="field-error" id={latitudeErrorId}>{errors[`${prefix}_latitude`]}</span>}</label>
      <label className="booking-field">Longitude<input name={`${prefix}_longitude`} type="number" required min={-180} max={180} step="any" inputMode="decimal" aria-invalid={Boolean(errors[`${prefix}_longitude`])} aria-describedby={`${helpId}${errors[`${prefix}_longitude`] ? ` ${longitudeErrorId}` : ''}`} placeholder="-122.4194" />{errors[`${prefix}_longitude`] && <span className="field-error" id={longitudeErrorId}>{errors[`${prefix}_longitude`]}</span>}</label>
    </div>
    <p className="booking-coordinate-help" id={helpId}>Coordinates identify the exact pickup point. Copy them from a trusted maps app by selecting the pin; enter latitude (north/south) first, then longitude (east/west). For example, 37.7749, -122.4194 is written latitude, longitude. In-app map search is not available.</p>
  </fieldset>;
}

export function BookingFormPage() {
  const { user } = useAuth();
  const createBooking = useCreateBooking();
  const [selectedNeeds, setSelectedNeeds] = useState<string[]>([]);
  const [assistanceOptions, setAssistanceOptions] = useState<string[]>([]);
  const [created, setCreated] = useState<Booking | null>(null);
  const [formError, setFormError] = useState('');
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  function toggle(value: string, values: string[], setValues: (next: string[]) => void) {
    setValues(values.includes(value) ? values.filter((item) => item !== value) : [...values, value]);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError('');
    setFieldErrors({});
    setCreated(null);
    const form = new FormData(event.currentTarget);
    const pickupLabel = String(form.get('pickup_label') || '').trim();
    const dropoffLabel = String(form.get('dropoff_label') || '').trim();
    const pickupLatRaw = String(form.get('pickup_latitude') || '');
    const pickupLonRaw = String(form.get('pickup_longitude') || '');
    const dropoffLatRaw = String(form.get('dropoff_latitude') || '');
    const dropoffLonRaw = String(form.get('dropoff_longitude') || '');
    const pickupLat = Number(pickupLatRaw);
    const pickupLon = Number(pickupLonRaw);
    const dropoffLat = Number(dropoffLatRaw);
    const dropoffLon = Number(dropoffLonRaw);
    const localDeparture = String(form.get('scheduled_at') || '');
    const errors: Record<string, string> = {};
    if (!pickupLabel) errors.pickup_label = 'Enter a pickup location.';
    if (!dropoffLabel) errors.dropoff_label = 'Enter a drop-off location.';
    if (!pickupLatRaw || !Number.isFinite(pickupLat) || pickupLat < -90 || pickupLat > 90) errors.pickup_latitude = 'Enter a latitude between -90 and 90.';
    if (!pickupLonRaw || !Number.isFinite(pickupLon) || pickupLon < -180 || pickupLon > 180) errors.pickup_longitude = 'Enter a longitude between -180 and 180.';
    if (!dropoffLatRaw || !Number.isFinite(dropoffLat) || dropoffLat < -90 || dropoffLat > 90) errors.dropoff_latitude = 'Enter a latitude between -90 and 90.';
    if (!dropoffLonRaw || !Number.isFinite(dropoffLon) || dropoffLon < -180 || dropoffLon > 180) errors.dropoff_longitude = 'Enter a longitude between -180 and 180.';
    if (!localDeparture || new Date(localDeparture).getTime() < Date.now() + 5 * 60_000) errors.scheduled_at = 'Choose a pickup time at least five minutes from now.';
    if (Object.keys(errors).length) { setFieldErrors(errors); return; }

    const wheelchair = selectedNeeds.includes('wheelchair') || selectedNeeds.includes('powered_wheelchair');
    const requirements: BookingWrite['accessibility_requirements'] = selectedNeeds
      .filter((need) => need !== 'wheelchair' && need !== 'powered_wheelchair')
      .map((need) => ({ need }));
    if (wheelchair) {
      requirements.push({
        need: selectedNeeds.includes('powered_wheelchair') ? 'powered_wheelchair' : 'wheelchair',
        ...(form.get('mobility_device') ? { mobility_device: String(form.get('mobility_device')) } : {}),
        requires_wheelchair_access: assistanceOptions.includes('access'),
        requires_ramp: assistanceOptions.includes('ramp'),
        requires_lift: assistanceOptions.includes('lift'),
      });
    }
    const payload: BookingWrite = {
      pickup_label: pickupLabel,
      pickup: { latitude: pickupLat, longitude: pickupLon },
      dropoff_label: dropoffLabel,
      dropoff: { latitude: dropoffLat, longitude: dropoffLon },
      scheduled_at: new Date(localDeparture).toISOString(),
      passenger_count: Number(form.get('passenger_count')),
      accessibility_requirements: requirements,
      special_assistance_instructions: String(form.get('assistance_instructions') || '').trim() || null,
      notes: String(form.get('notes') || '').trim() || null,
    };
    try {
      const formElement = event.currentTarget;
      setCreated(await createBooking.mutateAsync(payload));
      formElement.reset();
      setSelectedNeeds([]);
      setAssistanceOptions([]);
    } catch (error) {
      setFormError(errorMessage(error));
      if (error instanceof ApiRequestError && error.fields) setFieldErrors(error.fields);
    }
  }

  if (created) return <section className="booking-page section-wrap" aria-labelledby="booking-confirmed-title">
    <div className="booking-success-panel"><span className="success-mark" aria-hidden="true">✓</span><p className="eyebrow">REQUEST RECEIVED</p><h1 id="booking-confirmed-title">Your ride request is in.</h1><p>Booking <strong>#{created.id.slice(0, 8).toUpperCase()}</strong> is awaiting confirmation. A driver has not been assigned.</p><div className="booking-success-actions"><Link className="button button-primary" to={`/journeys/${created.id}`}>View booking details</Link><button className="button button-secondary" onClick={() => setCreated(null)}>Book another ride</button></div></div>
  </section>;

  return <section className="booking-page section-wrap" aria-labelledby="book-title">
    <header className="booking-page-heading"><p className="eyebrow"><span className="eyebrow-dot" /> PLAN A JOURNEY</p><h1 id="book-title">Where would you like to go{user ? `, ${user.full_name.split(' ')[0]}` : ''}?</h1><p>Share the details that help us understand the journey and assistance you need.</p></header>
    <form className="booking-form" onSubmit={submit} noValidate>
      <section className="booking-section"><div className="booking-section-heading"><span>01</span><div><h2>Journey details</h2><p>Tell us where and when to pick you up.</p></div></div>
        <div className="booking-location-grid"><LocationFields prefix="pickup" title="Pickup location" errors={fieldErrors} /><LocationFields prefix="dropoff" title="Drop-off location" errors={fieldErrors} /></div>
        <div className="booking-form-grid">
          <label className="booking-field">Pickup date and time<input name="scheduled_at" type="datetime-local" required min={localDateTimeMin()} aria-invalid={Boolean(fieldErrors.scheduled_at)} />{fieldErrors.scheduled_at && <span className="field-error">{fieldErrors.scheduled_at}</span>}</label>
          <label className="booking-field">Passengers<select name="passenger_count" defaultValue="1">{Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}</select></label>
        </div>
      </section>
      <section className="booking-section"><div className="booking-section-heading"><span>02</span><div><h2>Accessibility preferences</h2><p>Select only the support relevant to this ride.</p></div></div>
        <fieldset className="booking-options"><legend>Mobility and assistance needs</legend>{accessibilityOptions.map(([value, label]) => <label key={value} className="booking-option"><input type="checkbox" checked={selectedNeeds.includes(value)} onChange={() => toggle(value, selectedNeeds, setSelectedNeeds)} /><span>{label}</span></label>)}</fieldset>
        {(selectedNeeds.includes('wheelchair') || selectedNeeds.includes('powered_wheelchair')) && <div className="booking-wheelchair-options">
          <label className="booking-field">Mobility device<select name="mobility_device"><option value="">Choose if applicable</option><option value="manual_wheelchair">Manual wheelchair</option><option value="powered_wheelchair">Powered wheelchair</option><option value="scooter">Mobility scooter</option></select></label>
          <fieldset className="booking-options"><legend>Vehicle access needs</legend>{[['access','Wheelchair-accessible vehicle'],['ramp','Ramp access'],['lift','Lift access']].map(([value,label]) => <label className="booking-option" key={value}><input type="checkbox" checked={assistanceOptions.includes(value)} onChange={() => toggle(value, assistanceOptions, setAssistanceOptions)} /><span>{label}</span></label>)}</fieldset>
        </div>}
        <label className="booking-field booking-wide">Additional assistance instructions<textarea name="assistance_instructions" rows={3} maxLength={1000} placeholder="Share anything that would make boarding or the ride more comfortable." /></label>
      </section>
      <section className="booking-section"><div className="booking-section-heading"><span>03</span><div><h2>Anything else?</h2><p>Optional notes for your ride request.</p></div></div><label className="booking-field booking-wide">Journey notes<textarea name="notes" rows={3} maxLength={1000} placeholder="Landmarks, preferred pickup point, or other helpful context." /></label></section>
      {(Object.keys(fieldErrors).length > 0 || formError) && <div className="booking-alert" role="alert"><p>{formError || 'Please correct the highlighted fields before continuing.'}</p>{Object.entries(fieldErrors).map(([field, message]) => <span key={field}>{message}</span>)}</div>}
      <div className="booking-submit-row"><p>Your request remains unassigned until a later matching step.</p><button className="button button-primary" type="submit" disabled={createBooking.isPending}>{createBooking.isPending ? 'Sending request…' : 'Request this ride'} <span aria-hidden="true">→</span></button></div>
    </form>
  </section>;
}
