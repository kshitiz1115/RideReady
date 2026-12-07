import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useState } from 'react';
import { useAuth } from '../auth/AuthContext';
import { NotificationBell } from '../features/notifications/NotificationBell';

export function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [logoutError, setLogoutError] = useState('');

  async function signOut() {
    setLogoutError('');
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
        <NavLink to="/" className="brand" aria-label="MobilityMate home">
          <span className="brand-mark" aria-hidden="true">M</span>
          <span>Mobility<span className="brand-light">Mate</span></span>
        </NavLink>
        <nav aria-label="Main navigation" className="main-nav">
          <NavLink to="/" end>Home</NavLink>
          {user ? <NavLink to="/dashboard">Dashboard</NavLink> : <NavLink to="/login">Sign in</NavLink>}
          {user?.roles.includes('passenger') && <><NavLink to="/journeys">My journeys</NavLink><NavLink to="/passenger/assignments">Assignments</NavLink><NavLink to="/book">Book a ride</NavLink><NavLink to="/passenger/subscriptions">Subscriptions</NavLink></>}
          {user && (user.roles.includes('driver')
            ? <><NavLink to="/driver/dashboard">Driver portal</NavLink><NavLink to="/driver/offers">Offers</NavLink><NavLink to="/driver/assignments">Assignments</NavLink><NavLink to="/driver/emergency-incidents">Ride safety</NavLink></>
            : <NavLink to="/driver">Drive with us</NavLink>)}
          {user?.roles.includes('admin') && <><NavLink to="/admin/matching">Matching</NavLink><NavLink to="/admin/assignments">Assignment history</NavLink><NavLink to="/admin/emergency/incidents">Emergency response</NavLink><NavLink to="/admin/drivers">Operations</NavLink><NavLink to="/admin/billing">Billing</NavLink></>}
        </nav>
        <NotificationBell />
        {user
          ? <button className="header-action nav-button" type="button" onClick={signOut}>Sign out</button>
          : <NavLink className="header-action" to="/register">Get started <span aria-hidden="true">→</span></NavLink>}
      </header>
      {logoutError && <p className="logout-error" role="alert">{logoutError}</p>}
      <main id="main-content"><Outlet /></main>
      <footer className="site-footer"><span>MobilityMate</span><span>Movement should work for everyone.</span></footer>
    </div>
  );
}
