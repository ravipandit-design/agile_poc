import { useState } from 'react'
import ResultsTree from './components/ResultsTree'
import Timer from './components/Timer'
import SyncControl from './components/SyncControl'
import FileUpload from './components/FileUpload'

function App() {
  const [treeData, setTreeData] = useState(null)
  const [sessionId, setSessionId] = useState(null)
  const [isAnalyzing, setIsAnalyzing] = useState(false)
  const [isComplete, setIsComplete] = useState(false)
  const [timerActive, setTimerActive] = useState(false)

  const handleAnalysisStart = (newSessionId) => {
    console.log('Analysis started. Session ID:', newSessionId)
    // Update session ID if provided, otherwise keep existing
    if (newSessionId) {
      setSessionId(newSessionId)
    }
    setIsAnalyzing(true)
    setIsComplete(false)
    setTimerActive(true)
    // Clear tree data for new analysis
    setTreeData(null)
  }

  const handleAnalysisComplete = () => {
    console.log('Analysis completed - stopping timer but preserving value')
    setIsAnalyzing(false)
    setIsComplete(true)
    // Stop timer but preserve the final value
    setTimerActive(false)
  }

  const handleTreeUpdate = (dataOrUpdater) => {
    // Support both direct data and functional updater pattern
    if (typeof dataOrUpdater === 'function') {
      setTreeData((prev) => {
        const newData = dataOrUpdater(prev)
        const totalEpics = newData?.epics?.length || 0
        const totalStories = newData?.epics?.reduce((sum, e) => sum + (e.stories?.length || 0), 0) || 0
        const totalSubtasks = newData?.epics?.reduce(
          (sum, e) => sum + (e.stories?.reduce((s, st) => s + (st.subtasks?.length || 0), 0) || 0),
          0
        ) || 0
        const totalNodes = totalEpics + totalStories + totalSubtasks
        console.log(`Updating Tree. Total Nodes: ${totalNodes} (${totalEpics} Epics, ${totalStories} Stories, ${totalSubtasks} Subtasks)`)
        return newData
      })
    } else {
      // Direct data update (backward compatibility)
      const data = dataOrUpdater
      const totalEpics = data?.epics?.length || 0
      const totalStories = data?.epics?.reduce((sum, e) => sum + (e.stories?.length || 0), 0) || 0
      const totalSubtasks = data?.epics?.reduce(
        (sum, e) => sum + (e.stories?.reduce((s, st) => s + (st.subtasks?.length || 0), 0) || 0),
        0
      ) || 0
      const totalNodes = totalEpics + totalStories + totalSubtasks
      console.log(`Updating Tree. Total Nodes: ${totalNodes} (${totalEpics} Epics, ${totalStories} Stories, ${totalSubtasks} Subtasks)`)
      setTreeData(data)
    }
  }

  const handleStop = async () => {
    if (!sessionId) {
      console.warn('Stop requested but no session ID available')
      return
    }

    console.log('Sending stop request for session:', sessionId)
    try {
      const response = await fetch('http://localhost:8000/stop', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ session_id: sessionId }),
      })
      if (response.ok) {
        console.log('Stop request successful')
      } else {
        console.error('Stop request failed:', response.status)
      }
    } catch (error) {
      console.error('Error stopping generation:', error)
    }
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 to-slate-100">
      <div className="container mx-auto px-4 py-8">
        <header className="mb-8">
          <h1 className="text-4xl font-bold text-slate-800 mb-2">
            Deep-Reasoning Agile Agent
          </h1>
          <p className="text-slate-600">
            Generate Epics → User Stories → Subtasks from requirement documents
          </p>
        </header>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Column: Input & Controls */}
          <div className="lg:col-span-1 space-y-6">
            <div className="bg-white rounded-lg shadow-lg p-6">
              <h2 className="text-xl font-semibold text-slate-800 mb-4">
                Requirements Input
              </h2>
              <FileUpload
                onAnalysisStart={handleAnalysisStart}
                onAnalysisComplete={handleAnalysisComplete}
                onTreeUpdate={handleTreeUpdate}
                disabled={isAnalyzing}
                onStop={handleStop}
              />
            </div>

            <div className="bg-white rounded-lg shadow-lg p-6">
              <Timer active={timerActive} />
            </div>

            <div className="bg-white rounded-lg shadow-lg p-6">
              <SyncControl
                sessionId={sessionId}
                disabled={!isComplete}
                treeData={treeData}
                onSyncComplete={(updatedTree) => {
                  setTreeData(updatedTree)
                }}
              />
            </div>
          </div>

          {/* Right Column: Results Tree */}
          <div className="lg:col-span-2">
            <div className="bg-white rounded-lg shadow-lg p-6">
              <h2 className="text-xl font-semibold text-slate-800 mb-4">
                Generated Hierarchy
              </h2>
              {treeData ? (
                <ResultsTree data={treeData} />
              ) : (
                <div className="text-center py-12 text-slate-500">
                  {isAnalyzing ? (
                    <div className="space-y-4">
                      <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600 mx-auto"></div>
                      <p>Analyzing requirements and generating hierarchy...</p>
                    </div>
                  ) : (
                    <p>Start analysis to see the generated hierarchy</p>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default App

