import { useId, useState, type ReactNode } from 'react'
import type { CodeItem } from '../../shared/metadataStore'
import { codeLabel } from '../../shared/metadataStore'
import { catalogText } from '../data/growthInputCatalog'

const normalize = (value: string) => value.toLocaleLowerCase().replace(/\s/g, '')

/** Highlights the typed part of a suggestion; spaces are ignored like the matcher does. */
function highlight(label: string, query: string): ReactNode {
  const q = normalize(query)
  const compact: number[] = []
  for (let i = 0; i < label.length; i++) if (!/\s/.test(label[i])) compact.push(i)
  const at = normalize(label).indexOf(q)
  if (!q || at < 0) return label
  const start = compact[at], end = compact[at + q.length - 1] + 1
  return <>{label.slice(0, start)}<strong>{label.slice(start, end)}</strong>{label.slice(end)}</>
}

/**
 * A plain text input whose suggestions follow the typed text.
 * Matches that start with the text come first, then ones that contain it.
 * Free text is always allowed; choosing a suggestion only fills the field.
 */
export default function GrowthAutocomplete({ label, value, onChange, options, onPick, required, maxLength, placeholder }: {
  label: string; value: string; onChange: (value: string) => void
  options: CodeItem[]; onPick: (item: CodeItem) => void
  required?: boolean; maxLength?: number; placeholder?: string
}) {
  const listId = useId()
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const q = normalize(value)
  const groupOf = (item: CodeItem) => catalogText(item, 'category') || catalogText(item, 'language') ||
    codeLabel('GROWTH_SKILL_CATEGORY', catalogText(item, 'categoryCode'), '')
  const matches = !q ? [] : [
    ...options.filter(item => normalize(item.label).startsWith(q)),
    ...options.filter(item => !normalize(item.label).startsWith(q) && normalize(item.label).includes(q)),
  ].filter(item => normalize(item.label) !== q)
  const shown = open && matches.length > 0
  const pick = (item: CodeItem) => { onPick(item); setOpen(false); setActive(-1) }

  return <label>
    <span>{label}</span>
    <div className="gh-ac">
      <input role="combobox" aria-autocomplete="list" aria-expanded={shown} aria-controls={listId}
        aria-activedescendant={shown && active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off" required={required} maxLength={maxLength} placeholder={placeholder} value={value}
        onChange={event => { onChange(event.target.value); setOpen(true); setActive(-1) }}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        onKeyDown={event => {
          if (event.nativeEvent.isComposing || !shown) return
          if (event.key === 'ArrowDown') { event.preventDefault(); setActive(i => Math.min(i + 1, matches.length - 1)) }
          else if (event.key === 'ArrowUp') { event.preventDefault(); setActive(i => Math.max(i - 1, -1)) }
          else if (event.key === 'Enter' && active >= 0) { event.preventDefault(); pick(matches[active]) }
          else if (event.key === 'Escape') { event.preventDefault(); setOpen(false) }
        }} />
      {shown && <ul id={listId} role="listbox" className="gh-ac-list">
        {matches.map((item, index) => <li key={item.code} id={`${listId}-${index}`} role="option" aria-selected={index === active}
          className={index === active ? 'is-active' : undefined}
          onMouseDown={event => { event.preventDefault(); pick(item) }} onMouseEnter={() => setActive(index)}>
          <span>{highlight(item.label, value)}</span>{groupOf(item) && <small>{groupOf(item)}</small>}
        </li>)}
      </ul>}
    </div>
  </label>
}
