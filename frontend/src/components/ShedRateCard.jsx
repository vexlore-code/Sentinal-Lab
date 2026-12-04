import { count, percent } from '../lib/format'
import Icon from './Icon'

export default function ShedRateCard({ shed }) {
  if (!shed) return null
  return (
    <section className="dashboard-panel shed-panel" aria-label="Rate-limit shedding">
      <div className="panel-heading">
        <h2>
          <Icon name="shield" size={18} /> Mesh rate limiting
        </h2>
        <span className="panel-meta">This window</span>
      </div>
      <div className="shed-compare">
        <div>
          <span>Shed rate</span>
          <strong className="tabular">{percent(shed.shed_rate, 1)}</strong>
          <small>
            {count(shed.shed_requests)} of {count(shed.total_requests)} requests
            refused by the mesh rate limit
          </small>
        </div>
        <div>
          <span>User-visible error rate</span>
          <strong className="tabular">
            {percent(shed.user_visible_error_rate, 2)}
          </strong>
          <small>Errors reaching users after the exclusions</small>
        </div>
      </div>
    </section>
  )
}
