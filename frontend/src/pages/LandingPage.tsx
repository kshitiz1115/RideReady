import { Link } from 'react-router-dom';

export function LandingPage() {
  return (
    <div className="landing-page">
      <section className="hero section-wrap" aria-labelledby="hero-title">
        <div className="hero-copy">
          <p className="eyebrow"><span className="eyebrow-dot" /> A more thoughtful way to move</p>
          <h1 id="hero-title">Ready for every journey.<br /><span>On your terms.</span></h1>
          <p className="hero-description">A mobility companion built around the way you travel—with clearer choices, more confidence, and accessibility at every step.</p>
          <div className="hero-actions">
            <Link className="button button-primary" to="/dashboard">Explore your dashboard <span aria-hidden="true">↗</span></Link>
            <a className="text-link" href="#how-it-works">See how it works <span aria-hidden="true">↓</span></a>
          </div>
          <div className="trust-note"><span className="avatar-stack" aria-hidden="true"><i>J</i><i>A</i><i>M</i></span><span>Designed with people, for people.</span></div>
        </div>
        <div className="hero-art" aria-label="Illustration of an accessible city journey">
          <div className="art-sun" />
          <div className="art-label"><span className="pulse-dot" /> YOUR CITY, OPEN</div>
          <div className="route-line" />
          <div className="map-pin pin-start"><span>⌂</span></div>
          <div className="map-pin pin-end"><span>✦</span></div>
          <div className="art-building building-one" /><div className="art-building building-two" /><div className="art-building building-three" />
          <div className="art-card"><div className="art-card-icon">↗</div><div><strong>One step at a time</strong><small>Your next journey starts here</small></div></div>
          <div className="art-caption">A city that meets you where you are.</div>
        </div>
      </section>
      <section id="how-it-works" className="values-section">
        <div className="section-wrap values-inner">
          <div><p className="eyebrow">BUILT AROUND YOU</p><h2>Mobility that makes room<br />for <em>everyone.</em></h2></div>
          <div className="value-grid">
            <article className="value-card"><span className="value-number">01</span><h3>Know your options</h3><p>Make informed choices with useful, easy-to-understand journey information.</p></article>
            <article className="value-card"><span className="value-number">02</span><h3>Move with confidence</h3><p>Keep your plans and mobility needs in one calm, accessible place.</p></article>
            <article className="value-card"><span className="value-number">03</span><h3>Stay in control</h3><p>Your preferences shape your experience. You decide what works for you.</p></article>
          </div>
        </div>
      </section>
      <section className="closing-cta section-wrap"><div><p className="eyebrow">A BETTER JOURNEY BEGINS HERE</p><h2>Ready when you are.</h2></div><Link className="button button-dark" to="/dashboard">Get started <span aria-hidden="true">↗</span></Link></section>
    </div>
  );
}
