import { createBrowserRouter } from 'react-router-dom';
import { AppLayout } from './components/AppLayout';
import { DashboardPage } from './pages/DashboardPage';
import { LandingPage } from './pages/LandingPage';
import { LoginPage } from './pages/LoginPage';
import { RegisterPage } from './pages/RegisterPage';
import { RoleEntryPage } from './pages/RoleEntryPage';
import { ProtectedRoute } from './components/ProtectedRoute';
import { DriverPortalPage } from './pages/DriverPortalPage';
import { AdminDriversPage } from './pages/AdminDriversPage';
import { BookingFormPage } from './features/bookings/BookingFormPage';
import { RecurringBookingPage } from './features/bookings/RecurringBookingPage';
import { JourneysPage } from './pages/JourneysPage';
import { JourneyDetailsPage, RecurringJourneyDetailsPage } from './pages/JourneyDetailsPage';
import { DriverAssignmentDetailsPage, DriverAssignmentsPage, DriverDashboardPage, DriverOffersPage } from './features/driver-portal/DriverPortalPages';
import { AdminAssignmentHistoryPage, AdminMatchingDetailPage, AdminMatchingPage, PassengerAssignmentDetailsPage, PassengerAssignmentsPage } from './features/assignments/AssignmentPages';
import { SubscriptionBillingPage, SubscriptionCheckoutPage, SubscriptionFamilyPage, SubscriptionManagePage, SubscriptionOverviewPage } from './features/subscriptions/SubscriptionPages';
import { AdminBillingAuditPage, AdminBillingInvoiceDetailPage, AdminBillingInvoicesPage, AdminBillingOverviewPage, AdminBillingPaymentsPage, AdminBillingPlansPage, AdminBillingRefundsPage, AdminBillingRenewalsPage, AdminBillingSubscriptionDetailPage, AdminBillingSubscriptionsPage } from './features/admin-billing/AdminBillingPages';
import { NotificationCenterPage, NotificationPreferencesPage } from './features/notifications/NotificationPages';
import { DriverEmergencyIncidentsPage } from './features/emergency/DriverEmergencyIncidentsPage';
import { AdminEmergencyIncidentDetailsPage, AdminEmergencyIncidentsPage } from './features/emergency/AdminEmergencyPages';
import { AccessibilityProfilePage } from './pages/AccessibilityProfilePage';
import { DriverQualificationsPage } from './pages/DriverQualificationsPage';
import { AdminQualificationsPage } from './pages/AdminQualificationsPage';
import { GuardianChildrenPage } from './pages/GuardianChildrenPage';
import { GuardianChildAccessibilityPage } from './pages/GuardianChildAccessibilityPage';

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: '/', element: <LandingPage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/register', element: <RegisterPage /> },
      { path: '/choose-role', element: <RoleEntryPage /> },
      { path: '/passenger/login', element: <LoginPage expectedRole="passenger" /> },
      { path: '/passenger/register', element: <RegisterPage role="passenger" /> },
      { path: '/driver/login', element: <LoginPage expectedRole="driver" /> },
      { path: '/driver/register', element: <RegisterPage role="driver" /> },
      { element: <ProtectedRoute roles={['passenger', 'driver', 'caregiver', 'admin']} />, children: [
        { path: '/dashboard', element: <DashboardPage /> },
      ] },
      { element: <ProtectedRoute roles={['passenger']} />, children: [
        { path: '/book', element: <BookingFormPage /> },
        { path: '/book/recurring', element: <RecurringBookingPage /> },
        { path: '/journeys', element: <JourneysPage /> },
        { path: '/passenger/subscriptions', element: <SubscriptionOverviewPage /> },
        { path: '/passenger/subscriptions/checkout/:planId', element: <SubscriptionCheckoutPage /> },
        { path: '/passenger/subscriptions/manage', element: <SubscriptionManagePage /> },
        { path: '/passenger/subscriptions/billing', element: <SubscriptionBillingPage /> },
        { path: '/passenger/subscriptions/family', element: <SubscriptionFamilyPage /> },
        { path: '/passenger/assignments', element: <PassengerAssignmentsPage /> },
        { path: '/passenger/assignments/:targetType/:targetId', element: <PassengerAssignmentDetailsPage /> },
        { path: '/passenger/accessibility', element: <AccessibilityProfilePage /> },
        { path: '/journeys/recurring/:recurringId', element: <RecurringJourneyDetailsPage /> },
        { path: '/journeys/:bookingId', element: <JourneyDetailsPage /> },
      ] },
      { element: <ProtectedRoute roles={['passenger', 'driver', 'caregiver', 'admin']} />, children: [
        { path: '/notifications', element: <NotificationCenterPage /> },
        { path: '/notifications/preferences', element: <NotificationPreferencesPage /> },
      ] },
      { element: <ProtectedRoute roles={['caregiver']} />, children: [
        { path: '/guardian/children', element: <GuardianChildrenPage /> },
        { path: '/guardian/children/:childUserId/accessibility', element: <GuardianChildAccessibilityPage /> },
      ] },
      { element: <ProtectedRoute />, children: [{ path: '/driver', element: <DriverPortalPage /> }] },
      { element: <ProtectedRoute roles={['driver']} />, children: [
        { path: '/driver/dashboard', element: <DriverDashboardPage /> },
        { path: '/driver/offers', element: <DriverOffersPage /> },
        { path: '/driver/assignments', element: <DriverAssignmentsPage /> },
        { path: '/driver/assignments/:assignmentId', element: <DriverAssignmentDetailsPage /> },
        { path: '/driver/emergency-incidents', element: <DriverEmergencyIncidentsPage /> },
        { path: '/driver/qualifications', element: <DriverQualificationsPage /> },
      ] },
      { element: <ProtectedRoute roles={['admin']} />, children: [
        { path: '/admin/emergency/incidents', element: <AdminEmergencyIncidentsPage /> },
        { path: '/admin/emergency/incidents/:incidentId', element: <AdminEmergencyIncidentDetailsPage /> },
        { path: '/admin/drivers', element: <AdminDriversPage /> },
        { path: '/admin/qualifications', element: <AdminQualificationsPage /> },
        { path: '/admin/matching', element: <AdminMatchingPage /> },
        { path: '/admin/matching/:targetType/:targetId', element: <AdminMatchingDetailPage /> },
        { path: '/admin/assignments', element: <AdminAssignmentHistoryPage /> },
        { path: '/admin/billing', element: <AdminBillingOverviewPage /> },
        { path: '/admin/billing/plans', element: <AdminBillingPlansPage /> },
        { path: '/admin/billing/subscriptions', element: <AdminBillingSubscriptionsPage /> },
        { path: '/admin/billing/subscriptions/:subscriptionId', element: <AdminBillingSubscriptionDetailPage /> },
        { path: '/admin/billing/payments', element: <AdminBillingPaymentsPage /> },
        { path: '/admin/billing/refunds', element: <AdminBillingRefundsPage /> },
        { path: '/admin/billing/invoices', element: <AdminBillingInvoicesPage /> },
        { path: '/admin/billing/invoices/:invoiceId', element: <AdminBillingInvoiceDetailPage /> },
        { path: '/admin/billing/renewals', element: <AdminBillingRenewalsPage /> },
        { path: '/admin/billing/audit', element: <AdminBillingAuditPage /> },
      ] },
    ],
  },
]);
