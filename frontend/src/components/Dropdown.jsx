import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import Icon from './Icon'

export default function Dropdown({
  label,
  value,
  options,
  onChange,
  placeholder = 'Choose an option',
  disabled = false,
  searchable = options.length > 6,
  className = '',
  icon,
}) {
  const id = useId()
  const trigger = useRef(null)
  const panel = useRef(null)
  const search = useRef(null)
  const typeahead = useRef({ text: '', at: 0 })
  const [expanded, setExpanded] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(null)
  const [position, setPosition] = useState(null)
  const open = expanded && !disabled
  const positioned = position !== null
  const selected = options.find((option) => option.value === value)
  const filtered = options.filter((option) =>
    `${option.meta || ''} ${option.label} ${option.description || ''}`
      .toLocaleLowerCase()
      .includes(query.trim().toLocaleLowerCase()),
  )
  const enabled = filtered.filter((option) => !option.disabled)
  const activeOption = enabled.find((option) => option.value === active) || enabled[0]
  const activeId = activeOption
    ? `${id}-option-${options.indexOf(activeOption)}`
    : undefined

  function close(restoreFocus = false) {
    setExpanded(false)
    if (restoreFocus) trigger.current?.focus({ preventScroll: true })
  }

  function show(preferLast = false) {
    if (trigger.current?.matches(':disabled')) return
    setQuery('')
    const available = options.filter((option) => !option.disabled)
    setActive(
      (selected && !selected.disabled ? selected : preferLast ? available.at(-1) : available[0])?.value ?? null,
    )
    setPosition(null)
    setExpanded(true)
  }

  function choose(option) {
    if (option.disabled || trigger.current?.matches(':disabled')) {
      close()
      return
    }
    onChange(option.value)
    close(true)
  }

  function keyDown(event) {
    if (event.key === 'Escape' && open) {
      event.preventDefault()
      event.stopPropagation()
      close(true)
      return
    }
    if (event.key === 'Tab' && open) {
      // Return to the trigger before the browser advances to the next control.
      close(true)
      return
    }
    if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
      // Home/End inside the search field retain their text-editing meaning.
      if (event.target === search.current && ['Home', 'End'].includes(event.key)) return
      event.preventDefault()
      if (!open) {
        show(event.key === 'ArrowUp')
        if (event.key === 'Home' || event.key === 'End') {
          const available = options.filter((option) => !option.disabled)
          setActive((event.key === 'End' ? available.at(-1) : available[0])?.value ?? null)
        }
        return
      }
      const index = enabled.indexOf(activeOption)
      const next = event.key === 'Home' ? 0
        : event.key === 'End' ? enabled.length - 1
          : (index + (event.key === 'ArrowDown' ? 1 : -1) + enabled.length) % enabled.length
      setActive(enabled[next]?.value ?? null)
      return
    }
    if (event.key === 'Enter' || (event.key === ' ' && event.target !== search.current)) {
      event.preventDefault()
      if (!open) show()
      else if (activeOption) choose(activeOption)
      return
    }
    if (!searchable && event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault()
      const now = event.timeStamp
      const text = (now - typeahead.current.at > 700 ? '' : typeahead.current.text) + event.key.toLocaleLowerCase()
      typeahead.current = { text, at: now }
      const match = options.find((option) => !option.disabled && option.label.toLocaleLowerCase().startsWith(text))
      if (match) {
        if (open) setActive(match.value)
        else onChange(match.value)
      }
    }
  }

  useLayoutEffect(() => {
    if (!open) return undefined
    function place() {
      const rect = trigger.current.getBoundingClientRect()
      const viewport = window.visualViewport
      const width = viewport?.width || window.innerWidth
      const height = viewport?.height || window.innerHeight
      const offsetX = viewport?.offsetLeft || 0
      const offsetY = viewport?.offsetTop || 0
      const gap = 8
      const panelWidth = Math.max(0, Math.min(Math.max(rect.width, searchable ? 360 : 240), width - 24))
      const below = offsetY + height - rect.bottom - 20
      const above = rect.top - offsetY - 20
      const upwards = below < 240 && above > below
      const maxHeight = Math.max(0, Math.min(400, upwards ? above : below))
      setPosition({
        left: Math.max(offsetX + 12, Math.min(rect.right - panelWidth, offsetX + width - panelWidth - 12)),
        width: panelWidth,
        maxHeight,
        ...(upwards ? { bottom: window.innerHeight - rect.top + gap } : { top: rect.bottom + gap }),
      })
    }
    place()
    window.addEventListener('resize', place)
    window.addEventListener('scroll', place, true)
    window.visualViewport?.addEventListener('resize', place)
    window.visualViewport?.addEventListener('scroll', place)
    return () => {
      window.removeEventListener('resize', place)
      window.removeEventListener('scroll', place, true)
      window.visualViewport?.removeEventListener('resize', place)
      window.visualViewport?.removeEventListener('scroll', place)
    }
  }, [open, searchable])

  useEffect(() => {
    if (!open) return undefined
    function outside(event) {
      if (!trigger.current?.contains(event.target) && !panel.current?.contains(event.target)) setExpanded(false)
    }
    function blur() { setExpanded(false) }
    function focusOutside(event) {
      if (!trigger.current?.contains(event.target) && !panel.current?.contains(event.target)) setExpanded(false)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', focusOutside)
    window.addEventListener('blur', blur)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', focusOutside)
      window.removeEventListener('blur', blur)
    }
  }, [open])

  useEffect(() => {
    // A portal must respect both its own disabled state and parent fieldsets.
    const observer = new MutationObserver(() => {
      if (trigger.current?.matches(':disabled')) setExpanded(false)
    })
    observer.observe(trigger.current, { attributes: true, attributeFilter: ['disabled'] })
    for (let parent = trigger.current?.parentElement; parent; parent = parent.parentElement) {
      if (parent.tagName === 'FIELDSET') observer.observe(parent, { attributes: true, attributeFilter: ['disabled'] })
    }
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (open && positioned) search.current?.focus({ preventScroll: true })
  }, [open, positioned])

  useEffect(() => {
    if (open && activeId) document.getElementById(activeId)?.scrollIntoView({ block: 'nearest' })
  }, [open, activeId])

  return (
    <div className={`dropdown ${className}`}>
      <button
        ref={trigger}
        type="button"
        className="dropdown-trigger"
        role="combobox"
        aria-label={label}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? `${id}-list` : undefined}
        aria-activedescendant={open && !searchable ? activeId : undefined}
        disabled={disabled}
        title={selected ? `${selected.meta ? `${selected.meta} · ` : ''}${selected.label}` : placeholder}
        onClick={() => open ? close() : show()}
        onKeyDown={keyDown}
      >
        {icon && <Icon name={icon} size={16} />}
        {selected?.meta && <span className="dropdown-code">{selected.meta}</span>}
        <span className={`dropdown-value ${!selected || selected.value === '' ? 'is-placeholder' : ''}`}>{selected?.label || placeholder}</span>
        <Icon name="chevron" size={16} className="dropdown-chevron" />
      </button>
      {open && createPortal(
        <div ref={panel} className="dropdown-panel" style={{ ...position, visibility: position ? 'visible' : 'hidden' }} onKeyDown={keyDown}>
          {searchable && (
            <div className="dropdown-search">
              <Icon name="search" size={16} />
              <input
                ref={search}
                role="combobox"
                aria-label={`Search ${label}`}
                aria-autocomplete="list"
                aria-expanded="true"
                aria-controls={`${id}-list`}
                aria-activedescendant={activeId}
                placeholder="Search options…"
                autoComplete="off"
                spellCheck="false"
                value={query}
                onChange={(event) => { setQuery(event.target.value); setActive(null) }}
              />
            </div>
          )}
          <div className="dropdown-options" role="listbox" aria-label={label} id={`${id}-list`}>
            {filtered.map((option) => (
              <div
                id={`${id}-option-${options.indexOf(option)}`}
                key={option.value}
                role="option"
                aria-selected={option.value === value}
                aria-disabled={option.disabled || undefined}
                data-value={option.value}
                className={`dropdown-option ${activeOption === option ? 'is-active' : ''}`}
                onPointerMove={() => { if (!option.disabled) setActive(option.value) }}
                onPointerDown={(event) => event.preventDefault()}
                onClick={() => choose(option)}
              >
                {option.meta && <span className="dropdown-code">{option.meta}</span>}
                <span className="dropdown-option-copy">
                  <span>{option.label}</span>
                  {option.description && <small>{option.description}</small>}
                </span>
                <span className="dropdown-check">{option.value === value && <Icon name="check" size={16} />}</span>
              </div>
            ))}
          </div>
          {!filtered.length && <p className="dropdown-empty" role="status">No matching options. Try another search.</p>}
        </div>, document.body,
      )}
    </div>
  )
}
