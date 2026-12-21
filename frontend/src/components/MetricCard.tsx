import { formatNumber } from "../utils/formatters";
export default function MetricCard({ label, value }: { label: string; value: number | null }) {
  return <div className="metric-card"><dt>{label}</dt><dd>{formatNumber(value)} <small>т/га</small></dd></div>;
}
