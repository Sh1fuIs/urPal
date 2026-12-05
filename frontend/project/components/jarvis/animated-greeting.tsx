import { motion } from 'motion/react'

const LETTER_DELAY_S = 0.12
const LETTER_STAGGER_S = 0.045

export function AnimatedGreeting({ text }: { text: string }) {
  return (
    <>
      <span className="sr-only">{text}</span>
      <span aria-hidden="true">
        {Array.from(text).map((letter, index) => (
          <motion.span
            key={`${index}-${letter}`}
            initial={{ opacity: 0, y: 6, filter: 'blur(6px)' }}
            animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            transition={{ delay: LETTER_DELAY_S + index * LETTER_STAGGER_S, duration: 0.35, ease: 'easeOut' }}
            className="inline-block whitespace-pre"
          >
            {letter}
          </motion.span>
        ))}
      </span>
    </>
  )
}
