export function roleHome(user) {
  if (user?.role === 'state_admin') return '/admin';
  if (user?.role === 'officer') return '/officer/overview';
  return '/resident/dashboard';
}
