import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { NotificationBell } from '../features/notifications/NotificationBell';

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [logoutError, setLogoutError] = useState('');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const mobileMenuButton = useRef<HTMLButtonElement>(null);
  const mainNavigation = useRef<HTMLElement>(null);

  useEffect(() => {
    const mode = user?.passenger_profile?.interface_mode
      ?? (localStorage.getItem('rideready-interface-mode') as 'standard' | 'senior' | 'child' | null)
      ?? 'standard';
    document.body.dataset.interfaceMode = mode;
  }, [user]);

  useEffect(() => {
    if (mobileMenuOpen) mainNavigation.current?.querySelector<HTMLElement>('a, button')?.focus();
  }, [mobileMenuOpen]);

  async function signOut() {
    setLogoutError('');
    setMobileMenuOpen(false);
    try {
      await logout();
      navigate('/', { replace: true });
    } catch {
      setLogoutError('Sign out could not reach the service. Please try again.');
    }
  }

  return (
    <div className="min-h-screen">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <header className="site-header">
        <NavLink to="/" className="brand" aria-label="RideReady home">
          <img className="brand-logo" src="/rideready-logo.svg" alt="" width="38" height="38" />
          <span>Ride<span className="brand-light">Ready</span></span>
        </NavLink>
        <button
          ref={mobileMenuButton}
          className="mobile-nav-toggle"
          type="button"
          aria-expanded={mobileMenuOpen}
          aria-controls="primary-navigation"
          aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          onClick={() => setMobileMenuOpen((open) => !open)}
        >
          <span aria-hidden="true">{mobileMenuOpen ? '×' : '☰'}</span>
        </button>
        <div className="header-notifications"><NotificationBell /></div>
        <nav
          ref={mainNavigation}
          id="primary-navigation"
          aria-label="Main navigation"
          className={`main-nav${mobileMenuOpen ? ' is-open' : ''}`}
          onClick={(event) => {
            if (mobileMenuOpen && event.target instanceof HTMLElement && event.target.closest('a')) mobileMenuButton.current?.focus();
            setMobileMenuOpen(false);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape' && mobileMenuOpen) {
              setMobileMenuOpen(false);
              mobileMenuButton.current?.focus();
            }
          }}
        >
          <NavLink to="/" end>Home</NavLink>
          {user ? <NavLink to="/dashboard">Dashboard</NavLink> : <NavLink to="/choose-role">Sign in</NavLink>}
          {user?.roles.includes('passenger') && <><NavLink to="/journeys">My journeys</NavLink><NavLink to="/passenger/assignments">Assignments</NavLink><NavLink to="/passenger/accessibility">Accessibility</NavLink>{user.passenger_profile?.interface_mode !== 'child' && <NavLink to="/book">Book a ride</NavLink>}<NavLink to="/passenger/subscriptions">Subscriptions</NavLink></>}
          {user?.roles.includes('caregiver') && <NavLink to="/guardian/children">My children</NavLink>}
          {user && (user.roles.includes('driver')
            ? <><NavLink to="/driver/dashboard">Driver portal</NavLink><NavLink to="/driver/offers">Offers</NavLink><NavLink to="/driver/assignments">Assignments</NavLink><NavLink to="/driver/qualifications">Qualifications</NavLink><NavLink to="/driver/emergency-incidents">Ride safety</NavLink></>
            : <NavLink to="/driver">Drive with us</NavLink>)}
          {user?.roles.includes('admin') && <><NavLink to="/admin/matching">Matching</NavLink><NavLink to="/admin/assignments">Assignment history</NavLink><NavLink to="/admin/emergency/incidents">Emergency response</NavLink><NavLink to="/admin/drivers">Operations</NavLink><NavLink to="/admin/qualifications">Qualifications</NavLink><NavLink to="/admin/billing">Billing</NavLink></>}
          {user
            ? <button className="header-action nav-button" type="button" onClick={signOut}>Sign out</button>
            : <NavLink className="header-action" to="/choose-role">Get started <span aria-hidden="true">→</span></NavLink>}
        </nav>
      </header>
      {logoutError && <p className="logout-error" role="alert">{logoutError}</p>}
      <main id="main-content"><Outlet /></main>
      <footer className="site-footer"><span>RideReady</span><span>Movement should work for everyone.</span></footer>
    </div>
  );
}
