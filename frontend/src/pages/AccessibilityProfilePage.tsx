import { useEffect, useState, type FormEvent } from 'react';
import { useAuth } from '../auth/AuthContext';

type Profile = {
  assistance_preference: 'independent' | 'some_assistance' | 'full_assistance';
  assistance_instructions: string | null;
  interface_mode: 'standard' | 'senior' | 'child';
  accessibility_requirements: Array<{
    need: string;
    mobility_device: string | null;
    requires_wheelchair_access: boolean;
    requires_ramp: boolean;
    requires_lift: boolean;
    requires_transfer_assistance: boolean;
    required_qualifications: string[];
    notes: string | null;
  }>;
};

const needs = [
  ['wheelchair', 'Wheelchair accessibility'],
  ['powered_wheelchair', 'Powered wheelchair accessibility'],
  ['transfer_assistance', 'Assistance transferring'],
  ['walker', 'Walker support'],
  ['visual_assistance', 'Visual assistance'],
  ['hearing_assistance', 'Hearing assistance'],
  ['service_animal', 'Service animal accommodation'],
  ['extra_time', 'Extra boarding time'],
] as const;

export function AccessibilityProfilePage({ userId }: { userId?: string }) {
  const { apiRequest } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [selectedNeeds, setSelectedNeeds] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const profilePath = userId
    ? `users/${userId}/passenger-profile`
    : 'users/me/passenger-profile';
  const readOnly = !userId && profile?.interface_mode === 'child';

  useEffect(() => {
    void apiRequest<Profile>(profilePath)
      .then((loaded) => {
        setProfile(loaded);
        setSelectedNeeds(loaded.accessibility_requirements.map((item) => item.need));
      })
      .catch((cause) => setError(cause instanceof Error ? cause.message : 'Accommodation profile could not be loaded.'));
  }, [apiRequest, profilePath]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!profile || readOnly) return;
    setBusy(true); setError(''); setSuccess('');
    const form = new FormData(event.currentTarget);
    const accessibility_requirements = selectedNeeds.map((need) => ({
      need,
      ...((need === 'wheelchair' || need === 'powered_wheelchair') && form.get('mobility_device')
        ? { mobility_device: String(form.get('mobility_device')) }
        : {}),
      requires_wheelchair_access: need === 'wheelchair' || need === 'powered_wheelchair',
      requires_ramp: need === 'wheelchair',
      requires_lift: need === 'powered_wheelchair',
      requires_transfer_assistance: need === 'transfer_assistance',
      required_qualifications: need === 'visual_assistance' ? ['visual_assistance']
        : need === 'hearing_assistance' ? ['hearing_assistance']
        : need === 'transfer_assistance' ? ['transfer_assistance']
        : need === 'service_animal' ? ['service_animal']
        : need === 'wheelchair' || need === 'powered_wheelchair' ? ['wheelchair_assistance']
        : [],
      notes: String(form.get('notes') || '').trim() || null,
    }));
    try {
      const updated = await apiRequest<Profile>(profilePath, {
        method: 'PATCH',
        body: JSON.stringify({
          assistance_preference: String(form.get('assistance_preference')),
          assistance_instructions: String(form.get('assistance_instructions') || '').trim() || null,
          accessibility_requirements,
        }),
      });
      setProfile(updated);
      setSelectedNeeds(updated.accessibility_requirements.map((item) => item.need));
      setSuccess('Accommodation preferences saved.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Accommodation preferences could not be saved.');
    } finally {
      setBusy(false);
    }
  }

  if (!profile) return <main className="section-wrap phase13-page"><p role="status">Loading accommodation profile…</p>{error && <p role="alert" className="form-error">{error}</p>}</main>;
  return (
    <main className="section-wrap phase13-page">
      <header className="phase13-heading"><p className="eyebrow">ACCESSIBILITY PROFILE</p><h1>How can RideReady help?</h1><p>These are practical travel accommodations. They are not medical diagnoses.</p></header>
      {readOnly && <p className="child-mode-notice" role="status">Your guardian manages these preferences for your child account.</p>}
      <form className="phase13-panel" onSubmit={save}>
        <fieldset className="phase13-fieldset"><legend>Assistance level</legend>
          <label><span>Standard independence</span><select name="assistance_preference" defaultValue={profile.assistance_preference} disabled={readOnly || busy}><option value="independent">Independent</option><option value="some_assistance">Some assistance</option><option value="full_assistance">Full assistance</option></select></label>
        </fieldset>
        <fieldset className="phase13-fieldset"><legend>Accommodation requirements</legend><div className="phase13-check-grid">
          {needs.map(([value, label]) => <label key={value}><input type="checkbox" name="need" value={value} checked={selectedNeeds.includes(value)} disabled={readOnly || busy} onChange={() => setSelectedNeeds((current) => current.includes(value) ? current.filter((item) => item !== value) : [...current, value])} /><span>{label}</span></label>)}
        </div></fieldset>
        {selectedNeeds.some((need) => need === 'wheelchair' || need === 'powered_wheelchair') && <label className="phase13-field">Mobility device<select name="mobility_device" required disabled={readOnly || busy} defaultValue={profile.accessibility_requirements.find((item) => item.mobility_device)?.mobility_device ?? ''}><option value="" disabled>Choose a mobility device</option><option value="manual_wheelchair">Manual wheelchair</option><option value="powered_wheelchair">Powered wheelchair</option><option value="scooter">Mobility scooter</option></select></label>}
        <label className="phase13-field">Operational assistance instructions<textarea name="assistance_instructions" maxLength={2000} disabled={readOnly || busy} defaultValue={profile.assistance_instructions ?? ''} placeholder="Example: Please allow extra time at the entrance." /></label>
        <label className="phase13-field">Additional practical notes<textarea name="notes" maxLength={500} disabled={readOnly || busy} defaultValue={profile.accessibility_requirements.find((item) => item.notes)?.notes ?? ''} /></label>
        {error && <p className="form-error" role="alert">{error}</p>}
        {success && <p className="phase13-success" role="status">{success}</p>}
        {!readOnly && <button className="button button-primary" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save accommodation profile'}</button>}
      </form>
    </main>
  );
}
