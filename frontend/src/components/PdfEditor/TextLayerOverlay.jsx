import PropTypes from 'prop-types'
import { useMemo } from 'react'

export function TextLayerOverlay({ items, zoom, onChangeItem }) {
  const sortedItems = useMemo(
    () => [...items].sort((a, b) => a.screen.y - b.screen.y || a.screen.x - b.screen.x),
    [items],
  )

  return (
    <div className="absolute inset-0 pointer-events-none select-none">
      {sortedItems.map((item) => {
        const { x, y, width, height, fontSize } = item.screen
        const edited = item.text !== item.originalText

        return (
          <div
            key={item.id}
            contentEditable
            suppressContentEditableWarning
            className={`
              absolute pointer-events-auto outline-none
              rounded-sm
              ${edited ? 'bg-yellow-50/80 ring-1 ring-amber-300' : 'bg-transparent'}
              hover:bg-white/40 hover:ring-1 hover:ring-purple-300
            `}
            style={{
              left: x * zoom,
              top: y * zoom,
              width: width * zoom,
              height: height * zoom,
              fontSize: fontSize * zoom,
              lineHeight: 1.2,
              paddingInline: 1,
              paddingBlock: 0,
              whiteSpace: 'pre-wrap',
              overflow: 'hidden',
            }}
            onBlur={(e) => {
              const value = e.currentTarget.textContent ?? ''
              if (value !== item.text) {
                onChangeItem(item.id, value)
              }
            }}
            onKeyDown={(e) => {
              // Keep Enter as simple newline; avoid breaking layout too much
              if (e.key === 'Tab') {
                e.preventDefault()
              }
            }}
          >
            {item.text}
          </div>
        )
      })}
    </div>
  )
}

TextLayerOverlay.propTypes = {
  items: PropTypes.arrayOf(PropTypes.object).isRequired,
  zoom: PropTypes.number.isRequired,
  onChangeItem: PropTypes.func.isRequired,
}

