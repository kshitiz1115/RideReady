import { Navigate, useParams } from 'react-router-dom';
import { AccessibilityProfilePage } from './AccessibilityProfilePage';

export function GuardianChildAccessibilityPage() {
  const { childUserId } = useParams();
  return childUserId
    ? <AccessibilityProfilePage userId={childUserId} />
    : <Navigate to="/guardian/children" replace />;
}
