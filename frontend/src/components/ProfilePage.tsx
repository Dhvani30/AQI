import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';

import { authFetch, clearSession } from '../services/auth';
import type { HealthProfile, UserProfile } from '../services/auth';

interface ProfilePageProps {
  onLogout: () => void;
  onProfileSaved: (threshold: number) => void;
  onAccountUpdated: (token: string, username: string) => void;
}

const defaultHealthProfile: HealthProfile = {
  is_asthmatic: false,
  is_elderly: false,
  has_children: false,
  custom_threshold: null,
};

async function responseError(response: Response): Promise<string> {
  const body = await response.json().catch(() => null) as unknown;
  if (typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string') {
    return body.detail;
  }
  return `Request failed with HTTP ${response.status}`;
}

export default function ProfilePage({ onLogout, onProfileSaved, onAccountUpdated }: ProfilePageProps) {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [healthProfile, setHealthProfile] = useState<HealthProfile>(defaultHealthProfile);
  const [thresholdInput, setThresholdInput] = useState('');
  const [editingAccount, setEditingAccount] = useState(false);
  const [accountUsername, setAccountUsername] = useState('');
  const [accountEmail, setAccountEmail] = useState('');
  const [savingAccount, setSavingAccount] = useState(false);
  const [accountMessage, setAccountMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    authFetch('/users/me', { signal: controller.signal })
      .then(async (response) => {
        if (response.status === 401) {
          clearSession();
          onLogout();
          return;
        }
        if (!response.ok) throw new Error(await responseError(response));
        const user = await response.json() as UserProfile;
        setProfile(user);
        setAccountUsername(user.username);
        setAccountEmail(user.email);
        setHealthProfile(user.health_profile);
        setThresholdInput(user.health_profile.custom_threshold == null
          ? ''
          : String(user.health_profile.custom_threshold));
      })
      .catch((error: unknown) => {
        if (error instanceof Error && error.name === 'AbortError') return;
        setMessage(error instanceof Error ? error.message : 'Could not load your profile.');
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, [onLogout]);

  const setFlag = (key: keyof Pick<HealthProfile, 'is_asthmatic' | 'is_elderly' | 'has_children'>, value: boolean) => {
    setHealthProfile((current) => ({ ...current, [key]: value }));
    setMessage(null);
  };

  const setThreshold = (value: string) => {
    setThresholdInput(value);
    setMessage(null);
  };

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (thresholdInput !== '' && (!/^\d+$/.test(thresholdInput)
      || Number(thresholdInput) < 0 || Number(thresholdInput) > 500)) {
      setMessage('The custom threshold must be a whole number from 0 to 500.');
      return;
    }

    const updatedHealthProfile = {
      ...healthProfile,
      custom_threshold: thresholdInput === '' ? null : Number(thresholdInput),
    };
    setSaving(true);
    setMessage(null);
    try {
      const response = await authFetch('/users/me/health-profile', {
        method: 'PUT',
        body: JSON.stringify(updatedHealthProfile),
      });
      if (response.status === 401) {
        clearSession();
        onLogout();
        return;
      }
      if (!response.ok) throw new Error(await responseError(response));
      const result = await response.json() as { personal_threshold: number };
      setHealthProfile(updatedHealthProfile);
      setProfile((current) => current
        ? { ...current, health_profile: updatedHealthProfile, personal_threshold: result.personal_threshold }
        : current);
      onProfileSaved(result.personal_threshold);
      setMessage('Health profile saved.');
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not save your profile.');
    } finally {
      setSaving(false);
    }
  };

  const saveAccount = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSavingAccount(true);
    setAccountMessage(null);
    try {
      const response = await authFetch('/users/me/profile', {
        method: 'PUT',
        body: JSON.stringify({ username: accountUsername, email: accountEmail }),
      });
      if (response.status === 401) {
        clearSession();
        onLogout();
        return;
      }
      if (!response.ok) throw new Error(await responseError(response));
      const updated = await response.json() as { username: string; email: string; token: string };
      setProfile((current) => current
        ? { ...current, username: updated.username, email: updated.email }
        : current);
      onAccountUpdated(updated.token, updated.username);
      setEditingAccount(false);
      setAccountMessage('Account information updated.');
    } catch (error) {
      setAccountMessage(error instanceof Error ? error.message : 'Could not update account information.');
    } finally {
      setSavingAccount(false);
    }
  };

  const cancelAccountEdit = () => {
    setAccountUsername(profile?.username ?? '');
    setAccountEmail(profile?.email ?? '');
    setEditingAccount(false);
    setAccountMessage(null);
  };

  const logout = () => {
    clearSession();
    onLogout();
  };

  return (
    <div className="profile-page">
      <section className="profile-summary panel" aria-labelledby="profile-title">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">ACCOUNT</p>
            <h1 id="profile-title">Your profile</h1>
          </div>
          <div className="profile-summary-actions">
            {profile && !editingAccount && (
              <button className="profile-edit-button" type="button" onClick={() => {
                setAccountUsername(profile.username);
                setAccountEmail(profile.email);
                setAccountMessage(null);
                setEditingAccount(true);
              }}>
                Edit info
              </button>
            )}
            <button className="profile-logout" type="button" onClick={logout}>Log out</button>
          </div>
        </div>
        {loading ? (
          <p className="profile-status">Loading your profile...</p>
        ) : profile ? (
          <>
            {editingAccount ? (
              <form className="profile-account-form" onSubmit={saveAccount}>
                <label>
                  Username
                  <input type="text" minLength={3} maxLength={30} pattern="[A-Za-z0-9_.-]+"
                    autoComplete="username" required value={accountUsername}
                    onChange={(event) => setAccountUsername(event.target.value)} />
                </label>
                <label>
                  Email
                  <input type="email" maxLength={254} autoComplete="email" required value={accountEmail}
                    onChange={(event) => setAccountEmail(event.target.value)} />
                </label>
                <div className="profile-account-actions">
                  <button type="submit" disabled={savingAccount}>
                    {savingAccount ? 'Saving…' : 'Save info'}
                  </button>
                  <button type="button" className="profile-cancel-button" disabled={savingAccount}
                    onClick={cancelAccountEdit}>Cancel</button>
                  {accountMessage && <p role="status">{accountMessage}</p>}
                </div>
              </form>
            ) : (
              <>
                <dl className="profile-facts">
                  <div><dt>Username</dt><dd>{profile.username}</dd></div>
                  <div><dt>Email</dt><dd>{profile.email}</dd></div>
                  <div><dt>Personal alert threshold</dt><dd>{profile.personal_threshold} AQI</dd></div>
                </dl>
                {accountMessage && <p className="profile-status" role="status">{accountMessage}</p>}
              </>
            )}
          </>
        ) : (
          <p className="profile-status" role="status">{message ?? 'Profile information is unavailable.'}</p>
        )}
      </section>

      <section className="panel profile-health-panel" aria-labelledby="health-profile-title">
        <div className="panel-heading">
          <div>
            <p className="eyebrow">PERSONALIZATION</p>
            <h2 id="health-profile-title">Health sensitivity</h2>
          </div>
        </div>
        <p className="profile-description">
          Select the health factors that apply to your group. These settings personalize AQI alerts and do not replace medical advice.
        </p>
        <form className="profile-form" onSubmit={save}>
          <div className="profile-options">
            <label>
              <input type="checkbox" role="switch" aria-label="Asthma sensitivity"
                aria-describedby="profile-asthma-description" checked={healthProfile.is_asthmatic}
                onChange={(event) => setFlag('is_asthmatic', event.target.checked)} />
              <span className="profile-option-copy">
                <span className="profile-option-title">Asthma / Respiratory</span>
                <span className="profile-option-description" id="profile-asthma-description">
                  Earlier warnings for sensitive airways.
                </span>
              </span>
              <span className="profile-limit-chip">Limit 50</span>
            </label>
            <label>
              <input type="checkbox" role="switch" aria-label="Older adults 65 and over"
                aria-describedby="profile-elderly-description" checked={healthProfile.is_elderly}
                onChange={(event) => setFlag('is_elderly', event.target.checked)} />
              <span className="profile-option-copy">
                <span className="profile-option-title">Older adults 65+</span>
                <span className="profile-option-description" id="profile-elderly-description">
                  Gentler limits for everyday activity.
                </span>
              </span>
              <span className="profile-limit-chip">Limit 75</span>
            </label>
            <label>
              <input type="checkbox" role="switch" aria-label="Children"
                aria-describedby="profile-children-description" checked={healthProfile.has_children}
                onChange={(event) => setFlag('has_children', event.target.checked)} />
              <span className="profile-option-copy">
                <span className="profile-option-title">Children</span>
                <span className="profile-option-description" id="profile-children-description">
                  Extra care for developing lungs.
                </span>
              </span>
              <span className="profile-limit-chip">Limit 75</span>
            </label>
          </div>
          <label className="threshold-field">
            Custom alert threshold
            <span className="threshold-slider-row">
              <input
                aria-label="Custom alert threshold slider"
                type="range"
                min={0}
                max={500}
                step={1}
                value={thresholdInput === '' ? 100 : Number(thresholdInput)}
                aria-valuetext={`${thresholdInput || '100'} AQI`}
                onChange={(event) => setThreshold(event.target.value)}
              />
              <output aria-live="polite">{thresholdInput || '100'} AQI</output>
            </span>
            <input type="number" min={0} max={500} step={1} inputMode="numeric"
              placeholder="Used when no sensitivity is selected"
              value={thresholdInput} onChange={(event) => setThreshold(event.target.value)} />
          </label>
          <p className="profile-description profile-threshold-note">
            Selected health sensitivities take priority over a custom threshold. Without a sensitivity, the custom value is used; otherwise the default is 100 AQI.
          </p>
          <div className="profile-form-actions">
            <button
              type="submit"
              data-saved={message === 'Health profile saved.'}
              disabled={saving || loading || !profile}
            >
              {saving ? 'Saving…' : message === 'Health profile saved.' ? 'Saved' : 'Save health profile'}
            </button>
            {message && profile && <p role="status">{message}</p>}
          </div>
        </form>
      </section>

    </div>
  );
}
