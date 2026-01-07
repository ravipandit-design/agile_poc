import { useState } from 'react'
import axios from 'axios'

function SyncControl({ sessionId, disabled, onSyncComplete, treeData }) {
  const [projectKey, setProjectKey] = useState('')
  const [isSyncing, setIsSyncing] = useState(false)
  const [syncResult, setSyncResult] = useState(null)

  const handleSync = async () => {
    if (!projectKey.trim()) {
      alert('Please enter a Jira Project Key')
      return
    }

    if (!treeData || !treeData.epics || treeData.epics.length === 0) {
      alert('No tree data found. Please run analysis first.')
      return
    }

    setIsSyncing(true)
    setSyncResult(null)

    try {
      // Stateless sync: Send full tree data instead of relying on session
      const response = await axios.post('http://localhost:8000/sync-to-jira', {
        session_id: sessionId || undefined,  // Optional, for logging
        project_key: projectKey.trim(),
        full_tree_data: treeData,  // Send complete tree state
      })

      const createdKeys = response.data.created_keys || []
      const summary = response.data.summary || {}
      
      setSyncResult({
        success: true,
        message: response.data.message || `Successfully created ${createdKeys.length} issues`,
        createdKeys: createdKeys,
        projectKey: response.data.project_key,
        summary: summary,
      })

      // Notify parent to refresh tree (in a real app, we'd fetch updated tree)
      onSyncComplete(response.data)
    } catch (error) {
      setSyncResult({
        success: false,
        message: error.response?.data?.detail || error.message,
      })
    } finally {
      setIsSyncing(false)
    }
  }

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold text-slate-800">Sync to Jira</h3>
      
      <div>
        <label className="block text-sm font-medium text-slate-700 mb-2">
          Jira Project Key
        </label>
        <input
          type="text"
          value={projectKey}
          onChange={(e) => setProjectKey(e.target.value.toUpperCase())}
          placeholder="e.g., MYPROJ"
          disabled={disabled || isSyncing}
          className="w-full px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:bg-slate-100"
        />
      </div>

      <button
        onClick={handleSync}
        disabled={disabled || isSyncing || !projectKey.trim()}
        className="w-full bg-green-600 hover:bg-green-700 disabled:bg-slate-400 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors flex items-center justify-center gap-2"
      >
        {isSyncing ? (
          <>
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
            <span>Syncing...</span>
          </>
        ) : (
          'Sync to Jira'
        )}
      </button>

      {syncResult && (
        <div
          className={`p-4 rounded-lg ${
            syncResult.success
              ? 'bg-green-50 border border-green-200'
              : 'bg-red-50 border border-red-200'
          }`}
        >
          <p
            className={`text-sm font-medium ${
              syncResult.success ? 'text-green-800' : 'text-red-800'
            }`}
          >
            {syncResult.message}
          </p>
          {syncResult.success && syncResult.createdKeys && syncResult.createdKeys.length > 0 && (
            <div className="mt-3 space-y-2">
              <p className="text-xs font-semibold text-green-700">
                Created {syncResult.createdKeys.length} issues in project {syncResult.projectKey || 'Jira'}:
              </p>
              {syncResult.summary && (
                <p className="text-xs text-green-600">
                  {syncResult.summary.epics || 0} Epics, {syncResult.summary.stories || 0} Stories, {syncResult.summary.subtasks || 0} Subtasks
                </p>
              )}
              <div className="text-xs text-green-600 font-mono bg-green-50 p-2 rounded max-h-32 overflow-y-auto">
                {syncResult.createdKeys.slice(0, 10).join(', ')}
                {syncResult.createdKeys.length > 10 && ` ... and ${syncResult.createdKeys.length - 10} more`}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default SyncControl

