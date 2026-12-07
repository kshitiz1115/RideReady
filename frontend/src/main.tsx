import React from 'react';
import ReactDOM from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { RouterProvider } from 'react-router-dom';
import { router } from './router';
import { AuthProvider } from './auth/AuthContext';
import './styles.css';
import './auth/auth.css';
import './features/bookings/booking.css';
import './features/bookings/booking-overrides.css';
import './features/driver-portal/driver-portal.css';
import './features/assignments/assignment-pages.css';
import './features/admin-billing/admin-billing.css';
import './features/notifications/notifications.css';

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
});

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>
  </React.StrictMode>,
);
