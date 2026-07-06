import { motion } from 'framer-motion'

/** Low-opacity, drifting orange radial blobs behind the cream canvas --
 * tasteful ambient motion, never gaudy. Fixed + pointer-events-none so it
 * never interferes with the content in front of it. */
function AmbientBlobs() {
  return (
    <div className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <motion.div
        className="absolute -top-32 -left-24 h-[420px] w-[420px] rounded-full"
        style={{
          background: 'radial-gradient(circle, rgba(255,107,0,0.14), transparent 70%)',
          filter: 'blur(60px)',
        }}
        animate={{ x: [0, 30, 0], y: [0, 20, 0] }}
        transition={{ duration: 18, repeat: Infinity, ease: 'easeInOut' }}
      />
      <motion.div
        className="absolute -right-24 top-1/3 h-[380px] w-[380px] rounded-full"
        style={{
          background: 'radial-gradient(circle, rgba(255,138,76,0.12), transparent 70%)',
          filter: 'blur(55px)',
        }}
        animate={{ x: [0, -25, 0], y: [0, -15, 0] }}
        transition={{ duration: 22, repeat: Infinity, ease: 'easeInOut' }}
      />
      <motion.div
        className="absolute bottom-0 left-1/4 h-[340px] w-[340px] rounded-full"
        style={{
          background: 'radial-gradient(circle, rgba(255,107,0,0.10), transparent 70%)',
          filter: 'blur(50px)',
        }}
        animate={{ x: [0, 20, 0], y: [0, -25, 0] }}
        transition={{ duration: 20, repeat: Infinity, ease: 'easeInOut' }}
      />
    </div>
  )
}

export default AmbientBlobs
