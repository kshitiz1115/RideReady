import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { LandingPage } from './LandingPage';

describe('LandingPage', () => {
  it('introduces RideReady and links to the dashboard', () => {
    render(<MemoryRouter><LandingPage /></MemoryRouter>);
    expect(screen.getByRole('heading', { name: /ready for every journey/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /explore your dashboard/i })).toHaveAttribute('href', '/dashboard');
  });
});
