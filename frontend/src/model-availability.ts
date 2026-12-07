export type ModelAvailability = {
  workers: number;
  queued_jobs: number | null;
  eta_seconds: number | null;
};

export function hordeAvailability({workers, queued_jobs, eta_seconds}: ModelAvailability) {
  const eta = eta_seconds === null ? 'unknown' : eta_seconds < 60
    ? `${eta_seconds}s` : `${Math.floor(eta_seconds / 60).toLocaleString()}m ${eta_seconds % 60}s`;
  const queue = queued_jobs === null ? 'unknown'
    : `${queued_jobs.toLocaleString()} ${queued_jobs === 1 ? 'job' : 'jobs'}`;
  return `${workers.toLocaleString()} ${workers === 1 ? 'worker' : 'workers'} · Queue: ${queue} · Queue ETA: ${eta}`;
}
