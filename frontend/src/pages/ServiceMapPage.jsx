import ServiceMap from '../components/ServiceMap'
import AttributionPanel from '../components/AttributionPanel'

export default function ServiceMapPage({ slo, attribution }) {
  return (
    <div className="space-y-4">
      <ServiceMap attribution={attribution} slo={slo} />
      <AttributionPanel attribution={attribution} />
    </div>
  )
}
