import { config } from '@/lib/config';

/** GET /api/maintenance/ — set by staff in Admin → Maintenance. */
export interface MaintenanceStatus {
  /** The site is under maintenance right now. */
  active: boolean;
  /** Switched on, but the start time is still ahead. */
  scheduled: boolean;
  message?: string;
  starts_at?: string | null;
  ends_at?: string | null;
  server_time?: string;
}

export const NO_MAINTENANCE: MaintenanceStatus = { active: false, scheduled: false };

/** Fetches the maintenance switch, or null when it can't be read. The server
 *  render treats null as "open" so a backend hiccup never locks players out by
 *  mistake; the in-page re-check keeps its last known state instead. */
export async function fetchMaintenance(init?: RequestInit): Promise<MaintenanceStatus | null> {
  try {
    const res = await fetch(`${config.apiUrl}/maintenance/`, init ?? { next: { revalidate: 10 } });
    if (!res.ok) return null;
    return (await res.json()) as MaintenanceStatus;
  } catch {
    return null;
  }
}
