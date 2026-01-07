import { useState } from 'react'

function RequirementInput({ onAnalysisStart, onAnalysisComplete, onTreeUpdate, disabled }) {
  const [text, setText] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)

  const handleAnalyze = async () => {
    if (!text.trim()) {
      alert('Please enter requirement text')
      return
    }

    setIsStreaming(true)
    let sessionId = Date.now().toString()
    onAnalysisStart(sessionId)

    try {
      const response = await fetch('http://localhost:8000/analyze', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ requirement_text: text }),
      })

      if (!response.ok) {
        throw new Error('Analysis failed')
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()

      let treeData = {
        epics: [],
      }

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        const chunk = decoder.decode(value)
        const lines = chunk.split('\n')

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6))

              if (data.phase === 'start' && data.session_id) {
                // Update session ID from backend
                sessionId = data.session_id
                onAnalysisStart(sessionId)
              } else if (data.phase === 'epics' && data.data) {
                treeData.epics = data.data.map(epic => ({
                  ...epic,
                  jira_key: null,
                  stories: [],
                }))
                onTreeUpdate({ ...treeData })
              } else if (data.phase === 'stories' && data.data) {
                const epicIndex = data.epic_index
                if (treeData.epics[epicIndex]) {
                  treeData.epics[epicIndex].stories = data.data.map(story => ({
                    ...story,
                    jira_key: null,
                    subtasks: [],
                  }))
                  onTreeUpdate({ ...treeData })
                }
              } else if (data.phase === 'subtasks' && data.data) {
                const epicIndex = data.epic_index
                const storyIndex = data.story_index
                if (
                  treeData.epics[epicIndex] &&
                  treeData.epics[epicIndex].stories[storyIndex]
                ) {
                  treeData.epics[epicIndex].stories[storyIndex].subtasks =
                    data.data.map(subtask => ({
                      ...subtask,
                      jira_key: null,
                    }))
                  onTreeUpdate({ ...treeData })
                }
              } else if (data.phase === 'complete') {
                // Session ID is sent in complete message, update if provided
                if (data.session_id) {
                  sessionId = data.session_id
                  onAnalysisStart(sessionId)
                }
                onAnalysisComplete()
                setIsStreaming(false)
                return
              }
            } catch (e) {
              console.error('Error parsing SSE data:', e)
            }
          }
        }
      }
    } catch (error) {
      console.error('Analysis error:', error)
      alert('Analysis failed: ' + error.message)
      setIsStreaming(false)
      onAnalysisComplete()
    }
  }

  return (
    <div className="space-y-4">
      <textarea
        className="w-full h-64 p-3 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
        placeholder="Paste your requirement document here (PDF text, user stories, etc.)..."
        value={text}
        onChange={(e) => setText(e.target.value)}
        disabled={disabled || isStreaming}
      />
      <button
        onClick={handleAnalyze}
        disabled={disabled || isStreaming || !text.trim()}
        className="w-full bg-blue-600 hover:bg-blue-700 disabled:bg-slate-400 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
      >
        {isStreaming ? 'Analyzing...' : 'Analyze Requirements'}
      </button>
    </div>
  )
}

export default RequirementInput

