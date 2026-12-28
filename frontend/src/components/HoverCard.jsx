import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

// Generic hover popover: wraps any element, shows `content` after a short delay, and stays open while
// the pointer is on the card (so it can be read, scrolled and clicked). Rendered in a portal so no
// parent's overflow can clip it. Events inside the card never reach the element it floats over
// (React bubbles portal events through the component tree, which used to trigger the row/link behind).
//   side="below" (default) puts it under the trigger, "right" beside it (sidebar items).
export default function HoverCard({
  content, children, width = 360, delay = 450, side = 'below', as: Tag = 'span', className = '', disabled = false,
}) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ left: 0, top: 0, above: false })
  const triggerRef = useRef(null)
  const timers = useRef({})
  const overCard = useRef(false)

  const show = useCallback(() => {
    if (disabled) return
    clearTimeout(timers.current.hide)
    clearTimeout(timers.current.show)
    timers.current.show = setTimeout(() => {
      const r = triggerRef.current?.getBoundingClientRect()
      if (!r) return
      const vw = window.innerWidth, vh = window.innerHeight, m = 8
      if (side === 'right') {
        const left = Math.min(r.right + 10, vw - width - m)
        setPos({ left, top: Math.min(Math.max(m, r.top - 4), vh - 200), above: false })
      } else {
        const left = Math.min(Math.max(m, r.left), vw - width - m)
        const above = r.bottom + 360 > vh && r.top > 380
        setPos({ left, top: above ? r.top - 6 : r.bottom + 6, above })
      }
      setOpen(true)
    }, delay)
  }, [delay, disabled, side, width])

  const hide = useCallback(() => {
    clearTimeout(timers.current.show)
    clearTimeout(timers.current.hide)
    timers.current.hide = setTimeout(() => { if (!overCard.current) setOpen(false) }, 160)
  }, [])

  const dismiss = useCallback(() => {
    clearTimeout(timers.current.show)
    overCard.current = false
    setOpen(false)
  }, [])

  useEffect(() => () => { clearTimeout(timers.current.show); clearTimeout(timers.current.hide) }, [])
  useEffect(() => {
    if (!open) return
    const onKey = (e) => { if (e.key === 'Escape') dismiss() }
    document.addEventListener('keydown', onKey)
    window.addEventListener('scroll', dismiss, true)
    return () => { document.removeEventListener('keydown', onKey); window.removeEventListener('scroll', dismiss, true) }
  }, [open, dismiss])

  const stop = (e) => e.stopPropagation()
  return (
    <>
      <Tag ref={triggerRef} className={className}
        onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide} onMouseDown={() => clearTimeout(timers.current.show)}>
        {children}
      </Tag>
      {open && createPortal(
        <div
          onMouseEnter={() => { overCard.current = true; clearTimeout(timers.current.hide) }}
          onMouseLeave={() => { overCard.current = false; hide() }}
          onClick={stop} onMouseDown={stop} onDoubleClick={stop} onContextMenu={stop} onFocus={stop} onBlur={stop}
          onDragStart={(e) => { e.preventDefault(); e.stopPropagation() }}
          style={{ position: 'fixed', left: pos.left, top: pos.top, width, maxHeight: '80vh', overflowY: 'auto', zIndex: 80,
            transform: pos.above ? 'translateY(-100%)' : undefined }}
          className="card-surface p-4 shadow-2xl border border-white/[0.12] bg-surf-2 text-left normal-case tracking-normal font-normal cursor-default"
          role="tooltip"
        >
          {content}
        </div>,
        document.body,
      )}
    </>
  )
}
