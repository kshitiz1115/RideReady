import { NavLink, Outlet } from 'react-router-dom';

export function AppLayout() {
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
          <NavLink to="/dashboard">Dashboard</NavLink>
        </nav>
        <a className="header-action" href="/dashboard">Get started <span aria-hidden="true">→</span></a>
      </header>
      <main id="main-content"><Outlet /></main>
      <footer className="site-footer"><span>MobilityMate</span><span>Movement should work for everyone.</span></footer>
    </div>
  );
}
