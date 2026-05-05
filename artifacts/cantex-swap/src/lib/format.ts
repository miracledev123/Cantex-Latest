export function formatCurrency(value: string | number | undefined | null, decimals = 4): string {
  if (value === undefined || value === null) return "0.0000";
  const num = typeof value === "string" ? parseFloat(value) : value;
  if (isNaN(num)) return "0.0000";
  
  return new Intl.NumberFormat('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(num);
}

export function truncateAddress(address: string | null | undefined): string {
  if (!address) return "Unknown";
  if (address.length <= 12) return address;
  return `${address.slice(0, 6)}...${address.slice(-4)}`;
}

export function formatTimeAgo(dateString: string | null | undefined): string {
  if (!dateString) return "Never";
  const date = new Date(dateString);
  const now = new Date();
  // Clamp to 0 so client/server clock skew never produces negative seconds
  // (which used to make the heartbeat "tick" go from -3s to 3s instead of 0-3s).
  const seconds = Math.max(0, Math.floor((now.getTime() - date.getTime()) / 1000));

  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}
