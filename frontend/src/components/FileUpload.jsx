import { useState, useRef } from 'react'

function FileUpload({ onAnalysisStart, onAnalysisComplete, onTreeUpdate, disabled, onStop }) {
  const [file, setFile] = useState(null)
  const [isDragOver, setIsDragOver] = useState(false)
  const [isStreaming, setIsStreaming] = useState(false)
  const fileInputRef = useRef(null)
  const eventSourceRef = useRef(null)
  const abortControllerRef = useRef(null)
  const readerRef = useRef(null)

  const allowedTypes = ['.pdf', '.docx', '.txt']
  const maxFileSize = 10 * 1024 * 1024 // 10MB

  const validateFile = (file) => {
    const fileExt = '.' + file.name.split('.').pop().toLowerCase()
    if (!allowedTypes.includes(fileExt)) {
      alert(`Unsupported file type. Allowed: ${allowedTypes.join(', ')}`)
      return false
    }
    if (file.size > maxFileSize) {
      alert(`File size exceeds ${maxFileSize / 1024 / 1024}MB limit`)
      return false
    }
    return true
  }

  const handleFileSelect = (selectedFile) => {
    console.log(`User selected file: ${selectedFile.name}`)
    if (validateFile(selectedFile)) {
      setFile(selectedFile)
      console.log(`File validated: ${selectedFile.name} (${(selectedFile.size / 1024).toFixed(2)} KB)`)
    }
  }

  const handleDragOver = (e) => {
    e.preventDefault()
    setIsDragOver(true)
  }

  const handleDragLeave = (e) => {
    e.preventDefault()
    setIsDragOver(false)
  }

  const handleDrop = (e) => {
    e.preventDefault()
    setIsDragOver(false)
    
    const droppedFile = e.dataTransfer.files[0]
    if (droppedFile) {
      handleFileSelect(droppedFile)
    }
  }

  const handleFileInputChange = (e) => {
    const selectedFile = e.target.files[0]
    if (selectedFile) {
      handleFileSelect(selectedFile)
    }
  }

  const handleStop = () => {
    console.log('User clicked STOP GENERATION button')
    
    // Abort the fetch request properly
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      console.log('AbortController.abort() called')
    }
    
    // Close the reader if it exists
    if (readerRef.current) {
      readerRef.current.cancel()
      readerRef.current = null
      console.log('Stream reader cancelled')
    }
    
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
      console.log('SSE connection closed by frontend')
    }
    
    // Call stop endpoint
    if (onStop) {
      console.log('Calling stop endpoint')
      onStop()
    }
    
    setIsStreaming(false)
    onAnalysisComplete()
    
    // Clear refs to ensure clean state
    abortControllerRef.current = null
  }

  const handleAnalyze = async () => {
    if (!file) {
      alert('Please select a file')
      return
    }

    // Clean up any previous request first
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    if (readerRef.current) {
      readerRef.current.cancel()
    }

    console.log('Starting analysis for file:', file.name)
    setIsStreaming(true)
    
    // Create fresh AbortController for this request
    abortControllerRef.current = new AbortController()
    const sessionId = Date.now().toString()
    onAnalysisStart(sessionId)

    try {
      const formData = new FormData()
      formData.append('file', file)

      console.log('SSE Connection established')
      const response = await fetch('http://localhost:8000/analyze-file', {
        method: 'POST',
        body: formData,
        signal: abortControllerRef.current.signal, // Attach abort signal
      })

      if (!response.ok) {
        throw new Error('Analysis failed')
      }

      // Store session ID for stop functionality
      const currentSessionId = sessionId

      const reader = response.body.getReader()
      readerRef.current = reader // Store reader reference
      const decoder = new TextDecoder()

      // Initialize with empty tree - will be built incrementally
      // Buffer for incomplete lines (SSE can split across chunks)
      let buffer = ''

      while (true) {
        // Check if request was aborted
        if (abortControllerRef.current?.signal.aborted) {
          console.log('Request was aborted, stopping stream processing')
          break
        }
        
        const { done, value } = await reader.read()
        if (done) {
          console.log('Stream closed by server - analysis complete')
          // Process any remaining buffer
          if (buffer.trim()) {
            const lines = buffer.split('\n')
            for (const line of lines) {
              // Handle redundant 'data: ' prefixes using regex
              const jsonStr = line.replace(/^(data:\s*)+/i, '').trim()
              if (!jsonStr) continue  // Skip empty lines
              
              try {
                const data = JSON.parse(jsonStr)
                if (data.status === 'complete' || data.phase === 'complete') {
                  console.log('Analysis complete from buffer')
                  onAnalysisComplete()
                  setIsStreaming(false)
                  return
                }
              } catch (e) {
                console.error('Error parsing final buffer:', e)
              }
            }
          }
          // If stream closes without explicit complete message, treat as complete
          // Tree state should already be updated via onTreeUpdate calls
          onAnalysisComplete()
          setIsStreaming(false)
          break
        }

        // Decode chunk and append to buffer
        const chunk = decoder.decode(value, { stream: true })
        buffer += chunk
        const lines = buffer.split('\n')
        
        // Keep the last incomplete line in buffer
        buffer = lines.pop() || ''

        for (const line of lines) {
          // Handle redundant 'data: ' prefixes using regex
          // This handles cases like "data: data: {...}" or "data: data: data: {...}"
          const jsonStr = line.replace(/^(data:\s*)+/i, '').trim()
          
          // Skip empty lines (including lines that only contain 'data:' prefixes)
          if (!jsonStr) continue
          
          try {
            const data = JSON.parse(jsonStr)
            console.log('Received Event:', data.type || data.phase, data)

              if (data.phase === 'start' && data.session_id) {
                // Update session ID from backend
                const backendSessionId = data.session_id
                console.log('Backend session ID:', backendSessionId)
                onAnalysisStart(backendSessionId)
              } else if (data.phase === 'cancelled') {
                console.log('Generation cancelled by user')
                onAnalysisComplete()
                setIsStreaming(false)
                alert('Generation cancelled')
                return
              } else if (data.type === 'EPIC') {
                // Handle individual Epic - use functional update pattern
                console.log(`Received Epic ${data.index}: ${data.data.title}`)
                onTreeUpdate((prev) => {
                  const prevEpics = prev?.epics || []
                  // Ensure epics array is large enough
                  const newEpics = [...prevEpics]
                  while (newEpics.length <= data.index) {
                    newEpics.push({ stories: [] })
                  }
                  // Insert or update epic at the correct index
                  newEpics[data.index] = {
                    ...data.data,
                    jira_key: null,
                    stories: newEpics[data.index]?.stories || [],
                  }
                  console.log(`Updating Tree. Added Epic ${data.index}: ${data.data.title}`)
                  return { ...prev, epics: newEpics }
                })
              } else if (data.type === 'STORY') {
                // Handle individual Story - use functional update pattern
                const epicIndex = data.epic_index
                const storyIndex = data.index
                console.log(`Received Story ${storyIndex} for Epic ${epicIndex}: ${data.data.title}`)
                onTreeUpdate((prev) => {
                  const prevEpics = prev?.epics || []
                  if (!prevEpics[epicIndex]) {
                    console.warn(`Epic ${epicIndex} not found for Story ${storyIndex}`)
                    return prev  // Return unchanged if epic doesn't exist
                  }
                  
                  // Create new epic with updated stories array
                  const prevEpic = prevEpics[epicIndex]
                  const prevStories = prevEpic.stories || []
                  const newStories = [...prevStories]
                  
                  // Ensure stories array is large enough
                  while (newStories.length <= storyIndex) {
                    newStories.push({ subtasks: [] })
                  }
                  
                  // Insert or update story at the correct index
                  newStories[storyIndex] = {
                    ...data.data,
                    jira_key: null,
                    subtasks: newStories[storyIndex]?.subtasks || [],
                  }
                  
                  // Create new epics array with updated epic
                  const newEpics = [...prevEpics]
                  newEpics[epicIndex] = {
                    ...prevEpic,
                    stories: newStories,
                  }
                  
                  console.log(`Updating Tree. Added Story ${storyIndex} to Epic ${epicIndex}: ${data.data.title}`)
                  return { ...prev, epics: newEpics }
                })
              } else if (data.type === 'SUBTASK') {
                // Handle individual Subtask - use functional update pattern
                const epicIndex = data.epic_index
                const storyIndex = data.story_index
                const subtaskIndex = data.index
                console.log(`Received Subtask ${subtaskIndex} for Story ${storyIndex} (Epic ${epicIndex}): ${data.data.title}`)
                onTreeUpdate((prev) => {
                  const prevEpics = prev?.epics || []
                  if (
                    !prevEpics[epicIndex] ||
                    !prevEpics[epicIndex].stories ||
                    !prevEpics[epicIndex].stories[storyIndex]
                  ) {
                    console.warn(`Story ${storyIndex} in Epic ${epicIndex} not found for Subtask ${subtaskIndex}`)
                    return prev  // Return unchanged if story doesn't exist
                  }
                  
                  // Create new epic with updated story
                  const prevEpic = prevEpics[epicIndex]
                  const prevStory = prevEpic.stories[storyIndex]
                  const prevSubtasks = prevStory.subtasks || []
                  const newSubtasks = [...prevSubtasks]
                  
                  // Ensure subtasks array is large enough
                  while (newSubtasks.length <= subtaskIndex) {
                    newSubtasks.push({})
                  }
                  
                  // Insert or update subtask at the correct index
                  newSubtasks[subtaskIndex] = {
                    ...data.data,
                    jira_key: null,
                  }
                  
                  // Create new stories array with updated story
                  const newStories = [...prevEpic.stories]
                  newStories[storyIndex] = {
                    ...prevStory,
                    subtasks: newSubtasks,
                  }
                  
                  // Create new epics array with updated epic
                  const newEpics = [...prevEpics]
                  newEpics[epicIndex] = {
                    ...prevEpic,
                    stories: newStories,
                  }
                  
                  console.log(`Updating Tree. Added Subtask ${subtaskIndex} to Story ${storyIndex} (Epic ${epicIndex}): ${data.data.title}`)
                  return { ...prev, epics: newEpics }
                })
              } else if (data.status === 'complete' || (data.phase === 'complete' && data.status !== undefined)) {
                // Explicitly check for completion status
                console.log('Analysis complete - stopping timer', data)
                onAnalysisComplete()
                setIsStreaming(false)
                return
              } else if (data.phase === 'error') {
                console.error('Analysis Failed:', data.error)
                onAnalysisComplete()
                setIsStreaming(false)
                alert('Analysis failed: ' + data.error)
                return
              }
            } catch (e) {
              // Log parsing errors but don't crash - continue processing other lines
              console.error('Error parsing SSE data:', e, 'Line:', line.substring(0, 100))
            }
          }
          // Skip lines that don't start with 'data:' (after stripping)
          // This handles empty lines and other non-SSE lines gracefully
        }
      }
    catch (error) {
      // Handle errors and ensure UI doesn't get stuck
      // Don't show error if it was an abort (user-initiated stop)
      if (error.name === 'AbortError' || abortControllerRef.current?.signal.aborted) {
        console.log('Request was aborted by user')
      } else {
        console.error('Analysis Failed:', error)
        alert('Analysis failed: ' + (error.message || 'Unknown error'))
      }
      // Always stop the timer and set loading state to false
      setIsStreaming(false)
      onAnalysisComplete()
    } finally {
      // Clean up refs
      readerRef.current = null
      // Don't clear abortControllerRef here - it's cleared in handleStop
    }
  }

  return (
    <div className="space-y-4">
      {/* File Upload Area */}
      <div
        className={`border-2 border-dashed rounded-lg p-8 text-center transition-colors ${
          isDragOver
            ? 'border-blue-500 bg-blue-50'
            : 'border-slate-300 bg-slate-50'
        } ${disabled || isStreaming ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => !disabled && !isStreaming && fileInputRef.current?.click()}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,.txt"
          onChange={handleFileInputChange}
          className="hidden"
          disabled={disabled || isStreaming}
        />
        {file ? (
          <div className="space-y-2">
            <div className="text-green-600 font-semibold">✓ File Selected</div>
            <div className="text-sm text-slate-600">{file.name}</div>
            <div className="text-xs text-slate-500">
              {(file.size / 1024).toFixed(2)} KB
            </div>
            <button
              onClick={(e) => {
                e.stopPropagation()
                setFile(null)
                fileInputRef.current.value = ''
              }}
              className="text-xs text-red-600 hover:text-red-700 underline"
              disabled={disabled || isStreaming}
            >
              Remove
            </button>
          </div>
        ) : (
          <div className="space-y-2">
            <div className="text-4xl mb-2">📄</div>
            <div className="text-slate-700 font-medium">
              Drag & drop your file here
            </div>
            <div className="text-sm text-slate-500">or click to browse</div>
            <div className="text-xs text-slate-400 mt-2">
              Supported: PDF, DOCX, TXT (max 10MB)
            </div>
          </div>
        )}
      </div>

      {/* Action Buttons */}
      <div className="flex gap-2">
        <button
          onClick={handleAnalyze}
          disabled={disabled || isStreaming || !file}
          className="flex-1 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-400 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
        >
          {isStreaming ? 'Analyzing...' : 'Analyze Requirements'}
        </button>
        {isStreaming && (
          <button
            onClick={handleStop}
            className="bg-red-600 hover:bg-red-700 text-white font-semibold py-3 px-6 rounded-lg transition-colors"
          >
            STOP GENERATION
          </button>
        )}
      </div>
    </div>
  )
}

export default FileUpload

