import { motion } from 'framer-motion'
import type { ReactNode } from 'react'

/** The pilot system's signature ease/stagger, ported so every entrance in
 * this app moves the same way the reference product does. */
export const EASE = [0.22, 1, 0.36, 1] as const

interface RevealProps {
  children: ReactNode
  delay?: number
  className?: string
  viewport?: boolean
}

function Reveal({ children, delay = 0, className = '', viewport = true }: RevealProps) {
  const motionProps = viewport
    ? { whileInView: { opacity: 1, y: 0 }, viewport: { once: true, margin: '-60px' } }
    : { animate: { opacity: 1, y: 0 } }

  return (
    <motion.div
      initial={{ opacity: 0, y: 24 }}
      {...motionProps}
      transition={{ duration: 0.6, delay, ease: EASE }}
      className={className}
    >
      {children}
    </motion.div>
  )
}

export default Reveal
