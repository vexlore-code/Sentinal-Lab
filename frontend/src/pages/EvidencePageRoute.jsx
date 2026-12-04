import EvidencePage from '../components/EvidencePage'

export default function EvidencePageRoute({
  attribution,
  filter,
  onFilterChange,
}) {
  return (
    <EvidencePage
      attribution={attribution}
      filter={filter}
      onFilterChange={onFilterChange}
    />
  )
}
