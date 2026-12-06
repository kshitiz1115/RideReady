import { createBrowserRouter } from 'react-router-dom';
import { AppLayout } from './components/AppLayout';
import { DashboardPage } from './pages/DashboardPage';
import { LandingPage } from './pages/LandingPage';
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { ProtectedRoute } from './components/ProtectedRoute';
import { DriverPortalPage } from './pages/DriverPortalPage';
import { AdminDriversPage } from './pages/AdminDriversPage';
import { BookingFormPage } from './features/bookings/BookingFormPage';
import { RecurringBookingPage } from './features/bookings/RecurringBookingPage';
import { JourneysPage } from './pages/JourneysPage';
import { JourneyDetailsPage, RecurringJourneyDetailsPage } from './pages/JourneyDetailsPage';
import { DriverAssignmentDetailsPage, DriverAssignmentsPage, DriverDashboardPage, DriverOffersPage } from './features/driver-portal/DriverPortalPages';
import { AdminAssignmentHistoryPage, AdminMatchingDetailPage, AdminMatchingPage, PassengerAssignmentDetailsPage, PassengerAssignmentsPage } from './features/assignments/AssignmentPages';

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: '/', element: <LandingPage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { element: <ProtectedRoute roles={['passenger', 'driver', 'caregiver', 'admin']} />, children: [
        { path: '/dashboard', element: <DashboardPage /> },
      ] },
      { element: <ProtectedRoute roles={['passenger']} />, children: [
        { path: '/book', element: <BookingFormPage /> },
        { path: '/book/recurring', element: <RecurringBookingPage /> },
        { path: '/journeys', element: <JourneysPage /> },
        { path: '/passenger/assignments', element: <PassengerAssignmentsPage /> },
        { path: '/passenger/assignments/:targetType/:targetId', element: <PassengerAssignmentDetailsPage /> },
        { path: '/journeys/recurring/:recurringId', element: <RecurringJourneyDetailsPage /> },
        { path: '/journeys/:bookingId', element: <JourneyDetailsPage /> },
      ] },
      { element: <ProtectedRoute />, children: [{ path: '/driver', element: <DriverPortalPage /> }] },
      { element: <ProtectedRoute roles={['driver']} />, children: [
        { path: '/driver/dashboard', element: <DriverDashboardPage /> },
        { path: '/driver/offers', element: <DriverOffersPage /> },
        { path: '/driver/assignments', element: <DriverAssignmentsPage /> },
        { path: '/driver/assignments/:assignmentId', element: <DriverAssignmentDetailsPage /> },
      ] },
      { element: <ProtectedRoute roles={['admin']} />, children: [
        { path: '/admin/drivers', element: <AdminDriversPage /> },
        { path: '/admin/matching', element: <AdminMatchingPage /> },
        { path: '/admin/matching/:targetType/:targetId', element: <AdminMatchingDetailPage /> },
        { path: '/admin/assignments', element: <AdminAssignmentHistoryPage /> },
      ] },
    ],
  },
]);
