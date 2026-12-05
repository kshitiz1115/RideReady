import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { LandingPage } from './LandingPage';

describe('LandingPage', () => {
  it('introduces MobilityMate and links to the dashboard', () => {
    render(<MemoryRouter><LandingPage /></MemoryRouter>);
    expect(screen.getByRole('heading', { name: /your journey/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /explore your dashboard/i })).toHaveAttribute('href', '/dashboard');
  });
});
