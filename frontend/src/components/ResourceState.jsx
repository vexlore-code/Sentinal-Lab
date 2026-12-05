import Icon from './Icon'

export default function ResourceState({
  title,
  resource,
  className = 'card',
  children,
}) {
  if (resource?.data != null) return children
  return (
    <section
      className={`resource-state ${className}`}
      aria-label={title}
      aria-busy={resource?.loading || false}
    >
      <div>
        <Icon
          name={resource?.loading ? 'refresh' : 'activity'}
          size={18}
          className={resource?.loading ? 'animate-spin' : ''}
        />
        <h2>{title}</h2>
      </div>
      <p role="status">{resource?.loading ? 'Loading…' : 'Not available'}</p>
      {resource?.error && (
        <button className="button" onClick={resource.reload}>
          Try again
        </button>
      )}
    </section>
  )
}
