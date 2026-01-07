import { useState, useEffect, useRef } from 'react'

function Timer({ active }) {
  const [seconds, setSeconds] = useState(0)
  const intervalRef = useRef(null)
  const wasActiveRef = useRef(false)

  useEffect(() => {
    // If timer was active and now stopped, preserve the value
    if (wasActiveRef.current && !active) {
      // Timer stopped - keep the current value, don't reset
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
      wasActiveRef.current = false
      return
    }

    // If timer becomes active (new analysis starting), reset and start counting
    if (active && !wasActiveRef.current) {
      wasActiveRef.current = true
      // Reset timer for new analysis
      setSeconds(0)
      
      intervalRef.current = setInterval(() => {
        setSeconds((prev) => prev + 1)
      }, 1000)
    }

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
    }
  }, [active])

  const formatTime = (totalSeconds) => {
    const mins = Math.floor(totalSeconds / 60)
    const secs = totalSeconds % 60
    return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
  }

  return (
    <div className="text-center">
      <h3 className="text-lg font-semibold text-slate-800 mb-2">Analysis Timer</h3>
      <div className="text-4xl font-mono font-bold text-blue-600">
        {formatTime(seconds)}
      </div>
      <p className="text-sm text-slate-500 mt-2">
        {active ? 'Analysis in progress...' : seconds > 0 ? `Completed in ${formatTime(seconds)}` : 'Timer stopped'}
      </p>
    </div>
  )
}

export default Timer

