import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { useCreateRecurringBooking } from './api';
import { accessibilityOptions, LocationFields } from './BookingFormPage';
import { errorMessage } from './components';
import type { RecurringBooking, RecurringBookingWrite } from './types';

const weekDays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const todayLocal = () => {
  const today = new Date();
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
};

export function RecurringBookingPage() {
  const createSchedule = useCreateRecurringBooking();
  const [frequency, setFrequency] = useState<RecurringBookingWrite['frequency']>('weekly');
  const [repeatInterval, setRepeatInterval] = useState(1);
  const [weekdays, setWeekdays] = useState<number[]>([]);
  const [customUnit, setCustomUnit] = useState<'day' | 'week' | 'month'>('day');
  const [departureTime, setDepartureTime] = useState('09:00');
  const [startDate, setStartDate] = useState(todayLocal());
  const [endDate, setEndDate] = useState('');
  const [dayOfMonth, setDayOfMonth] = useState(1);
  const [needs, setNeeds] = useState<string[]>([]);
  const [vehicleNeeds, setVehicleNeeds] = useState<string[]>([]);
  const [created, setCreated] = useState<RecurringBooking | null>(null);
  const [error, setError] = useState('');

  const toggle = (value: string, values: string[], setter: (next: string[]) => void) => setter(
    values.includes(value) ? values.filter((item) => item !== value) : [...values, value],
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    const form = new FormData(event.currentTarget);
    const start = String(form.get('starts_on') || '');
    const end = String(form.get('ends_on') || '');
    if (start < todayLocal()) { setError('Start date must be today or later.'); return; }
    if (end && end < start) { setError('End date must be on or after the start date.'); return; }
    if (frequency === 'weekly' && weekdays.length === 0) { setError('Select at least one weekday for a weekly schedule.'); return; }
    if (frequency === 'custom' && customUnit === 'week' && weekdays.length === 0) { setError('Select at least one weekday for a custom weekly schedule.'); return; }

    const points = ['pickup', 'dropoff'].map((prefix) => ({
      label: String(form.get(`${prefix}_label`) || '').trim(),
      latitudeRaw: String(form.get(`${prefix}_latitude`) || ''), longitudeRaw: String(form.get(`${prefix}_longitude`) || ''),
      latitude: Number(form.get(`${prefix}_latitude`)), longitude: Number(form.get(`${prefix}_longitude`)),
    }));
    if (points.some((point) => !point.label || !point.latitudeRaw || !point.longitudeRaw || !Number.isFinite(point.latitude) || point.latitude < -90 || point.latitude > 90 || !Number.isFinite(point.longitude) || point.longitude < -180 || point.longitude > 180)) {
      setError('Enter valid pickup and drop-off labels and coordinates.'); return;
    }
    const intervalValue = String(form.get(frequency === 'custom' ? 'custom_interval' : 'interval_count') ?? '');
    const interval = Number(intervalValue);
    if (!Number.isInteger(interval) || interval < 1 || interval > 52) { setError('Interval must be between 1 and 52.'); return; }
    const accessibility: RecurringBookingWrite['accessibility_requirements'] = needs
      .filter((need) => need !== 'wheelchair' && need !== 'powered_wheelchair').map((need) => ({ need }));
    if (needs.includes('wheelchair') || needs.includes('powered_wheelchair')) {
      accessibility.push({
        need: needs.includes('powered_wheelchair') ? 'powered_wheelchair' : 'wheelchair',
        ...(form.get('mobility_device') ? { mobility_device: String(form.get('mobility_device')) } : {}),
        requires_wheelchair_access: vehicleNeeds.includes('access'),
        requires_ramp: vehicleNeeds.includes('ramp'),
        requires_lift: vehicleNeeds.includes('lift'),
      });
    }
    let customRule: RecurringBookingWrite['custom_rule'] = null;
    if (frequency === 'custom') {
      customRule = { unit: customUnit, interval };
      if (customUnit === 'week') customRule.weekdays = weekdays;
      if (customUnit === 'month') customRule.day_of_month = Number(form.get('day_of_month') || 1);
      if (customUnit === 'month' && (Number(customRule.day_of_month) < 1 || Number(customRule.day_of_month) > 31)) {
        setError('Day of month must be between 1 and 31.'); return;
      }
    }
    const payload: RecurringBookingWrite = {
      frequency,
      interval_count: frequency === 'custom' ? 1 : interval,
      weekdays: frequency === 'weekly' ? [...weekdays].sort() : null,
      custom_rule: customRule,
      starts_on: start,
      ends_on: end || null,
      local_time: String(form.get('local_time') || ''),
      timezone_name: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
      pickup_label: points[0].label,
      pickup: { latitude: points[0].latitude, longitude: points[0].longitude },
      dropoff_label: points[1].label,
      dropoff: { latitude: points[1].latitude, longitude: points[1].longitude },
      passenger_count: Number(form.get('passenger_count') || 1),
      accessibility_requirements: accessibility,
      special_assistance_instructions: String(form.get('assistance_instructions') || '').trim() || null,
      cancellation_cutoff_minutes: Number(form.get('cancellation_cutoff_minutes') || 0),
    };
    try {
      setCreated(await createSchedule.mutateAsync(payload));
    } catch (cause) { setError(errorMessage(cause)); }
  }

  if (created) return <section className="booking-page section-wrap">
    <div className="booking-success-panel"><span className="success-mark" aria-hidden="true">✓</span><p className="eyebrow">SCHEDULE SAVED</p><h1>Your recurring ride is set.</h1><p>{created.frequency} schedule from <strong>{created.pickup_label}</strong> to <strong>{created.dropoff_label}</strong> starts {created.starts_on}. Individual rides will appear as occurrences are generated.</p><div className="booking-success-actions"><Link className="button button-primary" to={`/journeys/recurring/${created.id}`}>Manage this schedule</Link><button className="button button-secondary" onClick={() => setCreated(null)}>Create another schedule</button></div></div>
  </section>;

  return <section className="booking-page section-wrap" aria-labelledby="recurring-title">
    <header className="booking-page-heading"><p className="eyebrow"><span className="eyebrow-dot" /> A ROUTINE THAT WORKS</p><h1 id="recurring-title">Plan rides that repeat.</h1><p>Set a recurring journey and keep its days and pickup time predictable.</p></header>
    <form className="booking-form" onSubmit={submit} noValidate>
      <section className="booking-section"><div className="booking-section-heading"><span>01</span><div><h2>Route and timing</h2><p>Location labels and coordinates are required for both ends of the trip.</p></div></div>
        <div className="booking-location-grid"><LocationFields prefix="pickup" title="Pickup location" /><LocationFields prefix="dropoff" title="Drop-off location" /></div>
        <div className="booking-form-grid">
          <label className="booking-field">Repeat<select value={frequency} onChange={(event) => setFrequency(event.target.value as typeof frequency)}><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="custom">Custom interval</option></select></label>
          {frequency !== 'custom' && <label className="booking-field">Repeat every<input name="interval_count" type="number" min={1} max={52} value={repeatInterval} onChange={(event) => setRepeatInterval(Number(event.target.value))} required /><span className="booking-field-help">{frequency === 'daily' ? 'days' : frequency === 'weekly' ? 'weeks' : 'months'}</span></label>}
          {frequency === 'custom' && <><label className="booking-field">Custom interval unit<select value={customUnit} onChange={(event) => setCustomUnit(event.target.value as typeof customUnit)}><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></select></label><label className="booking-field">Repeat every<input name="custom_interval" type="number" min={1} max={52} value={repeatInterval} onChange={(event) => setRepeatInterval(Number(event.target.value))} required /><span className="booking-field-help">{customUnit}s</span></label></>}
          {(frequency === 'weekly' || frequency === 'custom' && customUnit === 'week') && <fieldset className="booking-options booking-wide"><legend>Choose weekdays</legend><div className="weekday-grid">{weekDays.map((day, index) => <label className="booking-option" key={day}><input type="checkbox" checked={weekdays.includes(index)} onChange={() => toggle(String(index), weekdays.map(String), (next) => setWeekdays(next.map(Number)))} /><span>{day}</span></label>)}</div></fieldset>}
          {frequency === 'custom' && customUnit === 'month' && <label className="booking-field">Day of the month<input name="day_of_month" type="number" min={1} max={31} value={dayOfMonth} onChange={(event) => setDayOfMonth(Number(event.target.value))} required /><span className="booking-field-help">If that day does not exist, the last day of the month is used.</span></label>}
          <label className="booking-field">Start date<input name="starts_on" type="date" min={todayLocal()} value={startDate} onChange={(event) => setStartDate(event.target.value)} required /></label>
          <label className="booking-field">End date <span className="field-optional">Optional</span><input name="ends_on" type="date" min={startDate || todayLocal()} value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label>
          <label className="booking-field">Departure time<input name="local_time" type="time" value={departureTime} onChange={(event) => setDepartureTime(event.target.value)} required /><span className="booking-field-help">Time zone: {Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'}</span></label>
          <label className="booking-field">Passengers<select name="passenger_count" defaultValue="1">{Array.from({ length: 12 }, (_, i) => <option value={i + 1} key={i}>{i + 1}</option>)}</select></label>
        </div>
        <div className="recurrence-preview" aria-live="polite"><strong>Schedule summary</strong><p>{frequency === 'weekly' && weekdays.length ? `Every ${repeatInterval > 1 ? `${repeatInterval} weeks on ` : ''}${weekdays.map((day) => weekDays[day]).join(', ')}` : frequency === 'custom' ? `Every ${repeatInterval} ${customUnit}${repeatInterval === 1 ? '' : 's'}${customUnit === 'week' && weekdays.length ? ` on ${weekdays.map((day) => weekDays[day]).join(', ')}` : customUnit === 'month' ? ` on day ${dayOfMonth}` : ''}` : `Every ${repeatInterval} ${frequency === 'daily' ? 'day' : frequency === 'monthly' ? `month on day ${new Date(`${startDate}T12:00:00`).getDate()}` : 'week'}${repeatInterval === 1 ? '' : 's'}`} at {departureTime} · {Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'} · starts {startDate}{endDate ? ` · ends ${endDate}` : ''}</p></div>
      </section>
      <section className="booking-section"><div className="booking-section-heading"><span>02</span><div><h2>Accessibility preferences</h2><p>These preferences will be attached to this recurring schedule.</p></div></div>
        <fieldset className="booking-options"><legend>Mobility and assistance needs</legend><div className="accessibility-grid">{accessibilityOptions.map(([value, label]) => <label key={value} className="booking-option"><input type="checkbox" checked={needs.includes(value)} onChange={() => toggle(value, needs, setNeeds)} /><span>{label}</span></label>)}</div></fieldset>
        {(needs.includes('wheelchair') || needs.includes('powered_wheelchair')) && <div className="booking-wheelchair-options"><label className="booking-field">Mobility device<select name="mobility_device"><option value="">Choose if applicable</option><option value="manual_wheelchair">Manual wheelchair</option><option value="powered_wheelchair">Powered wheelchair</option><option value="scooter">Mobility scooter</option></select></label><fieldset className="booking-options"><legend>Vehicle access needs</legend>{[['access','Wheelchair-accessible vehicle'],['ramp','Ramp access'],['lift','Lift access']].map(([value,label]) => <label className="booking-option" key={value}><input type="checkbox" checked={vehicleNeeds.includes(value)} onChange={() => toggle(value, vehicleNeeds, setVehicleNeeds)} /><span>{label}</span></label>)}</fieldset></div>}
        <label className="booking-field booking-wide">Additional assistance instructions<textarea name="assistance_instructions" rows={3} maxLength={1000} /></label>
      </section>
      {error && <div className="booking-alert" role="alert">{error}</div>}
      <div className="booking-submit-row"><p>You can pause, resume, or cancel this schedule later.</p><button type="submit" className="button button-primary" disabled={createSchedule.isPending}>{createSchedule.isPending ? 'Saving schedule…' : 'Save recurring schedule'} <span aria-hidden="true">→</span></button></div>
    </form>
  </section>;
}
